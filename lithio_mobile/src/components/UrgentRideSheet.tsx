/**
 * UrgentRideSheet.tsx — Pedido «Urgente» en 2 toques
 *
 * Toque 1 (en el inicio): abre esta hoja con la ruta de siempre ya puesta
 * (la más frecuente o la última, desde la zona elegida) y Li⁺ como pago.
 * Toque 2: «Pedir ahora». El servidor elige la moto: el favorito si está
 * libre, si no uno de la misma zona y si no cualquiera; si nadie acepta en
 * 60 s, el pedido pasa solo al siguiente conductor.
 */

import React, { useEffect, useMemo, useState } from 'react';
import { Modal, View, Text, Pressable, ScrollView, ActivityIndicator } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { theme, themed } from '../constants/theme';
import { Icon } from './ui/Icon';
import { Avatar } from './ui/Avatar';
import { PressableScale } from './brand/PressableScale';
import { PulseRing } from './brand/PulseRing';
import { Sheen } from './ui/Motion';
import Animated, { FadeIn } from 'react-native-reanimated';
import { hapticError, hapticSelect, hapticSuccess } from '../services/haptics';
import { apiService, TopupMethod } from '../services/api';
import { formatBs, formatLi, formatShortDate, formatUsd, useBcvRate } from '../services/rates';
import { arrivalTime, placeName } from '../utils/text';
import { MIN_DIAMOND_PAYMENT } from './RequestRideModal';
import type { Driver, PaymentMethod, PresetRoute, Ride } from '../types';

export interface UrgentRoute {
  origin: string;
  destination: string;
  fare: number;
  minutes: number;
  scope?: 'interna' | 'externa';
}

const norm = (value: string) =>
  value
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim();

/** «BIBLIOTECA» está en la zona «Biblioteca Marcel Roche»; «UNC» en «Canchas de la UNC». */
export function placeInZone(place: string, zone: string | null): boolean {
  if (!zone) return false;
  const p = norm(place);
  const z = norm(zone);
  return Boolean(p) && (z.includes(p) || p.includes(z));
}

/** Ruta del catálogo en ese sentido (el servidor acepta las rutas invertidas). */
function resolve(routes: PresetRoute[], origin: string, destination: string): UrgentRoute | null {
  const route =
    routes.find((r) => r.origin === origin && r.destination === destination) ||
    routes.find((r) => r.origin === destination && r.destination === origin);
  return route ? { origin, destination, fare: route.fare_usd, minutes: route.estimated_minutes, scope: route.scope } : null;
}

/**
 * Opciones de ruta para el pedido urgente, la primera es la propuesta:
 * 1) las rutas que más repite el pasajero, empezando por las que salen de su zona
 *    (o vuelven desde ella: si siempre va UNC → Biblioteca y está en la Biblioteca, propone volver);
 * 2) sin historial, las rutas populares del catálogo que salen de su zona.
 */
export function urgentRouteOptions(history: Ride[], routes: PresetRoute[], zone: string | null): UrgentRoute[] {
  const stats = new Map<string, { origin: string; destination: string; count: number; last: number }>();
  history.forEach((ride, index) => {
    const key = `${ride.origin}→${ride.destination}`;
    const recency = history.length - index; // el historial llega del más reciente al más viejo
    const prev = stats.get(key);
    stats.set(key, {
      origin: ride.origin,
      destination: ride.destination,
      count: (prev?.count ?? 0) + 1,
      last: Math.max(prev?.last ?? 0, recency),
    });
  });
  const frequent = [...stats.values()].sort((a, b) => b.count - a.count || b.last - a.last);

  const candidates: UrgentRoute[] = [];
  const push = (route: UrgentRoute | null) => {
    if (route && !candidates.some((c) => c.origin === route.origin && c.destination === route.destination)) {
      candidates.push(route);
    }
  };
  if (zone) {
    frequent.filter((f) => placeInZone(f.origin, zone)).forEach((f) => push(resolve(routes, f.origin, f.destination)));
    frequent
      .filter((f) => placeInZone(f.destination, zone))
      .forEach((f) => push(resolve(routes, f.destination, f.origin)));
  }
  frequent.forEach((f) => push(resolve(routes, f.origin, f.destination)));
  const popular = [...routes].sort((a, b) => Number(b.popular) - Number(a.popular));
  if (zone) {
    popular.filter((r) => placeInZone(r.origin, zone)).forEach((r) => push(resolve(routes, r.origin, r.destination)));
    popular.filter((r) => placeInZone(r.destination, zone)).forEach((r) => push(resolve(routes, r.destination, r.origin)));
  }
  popular.forEach((r) => push(resolve(routes, r.origin, r.destination)));
  return candidates.slice(0, 4);
}


interface Props {
  visible: boolean;
  routes: PresetRoute[];
  /** Viajes anteriores del pasajero (null: todavía cargando). */
  history: Ride[] | null;
  zone: string | null;
  /** «Pedir a Ana»: se le ofrece primero a este conductor. */
  preferredDriver: Driver | null;
  nearCount: number;
  totalCount: number;
  onClose: () => void;
  onConfirm: (route: UrgentRoute, payment: PaymentMethod) => Promise<void>;
  onRecharge?: (method: TopupMethod) => void;
}

type UrgentPayment = 'diamantes' | 'efectivo' | 'pase';

export const UrgentRideSheet: React.FC<Props> = ({
  visible,
  routes,
  history,
  zone,
  preferredDriver,
  nearCount,
  totalCount,
  onClose,
  onConfirm,
  onRecharge,
}) => {
  const insets = useSafeAreaInsets();
  const bcv = useBcvRate();
  const options = useMemo(() => urgentRouteOptions(history ?? [], routes, zone), [history, routes, zone]);
  const [choice, setChoice] = useState(0);
  const [payment, setPayment] = useState<UrgentPayment>('diamantes');
  const [paymentPicked, setPaymentPicked] = useState(false);
  const [balance, setBalance] = useState<number | null>(null);
  const [passes, setPasses] = useState(0);
  const [passesExpireAt, setPassesExpireAt] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!visible) return;
    let cancelled = false;
    setChoice(0);
    setPaymentPicked(false);
    setSubmitting(false);
    setError(null);
    setBalance(null);
    apiService.getWallet().then((w) => !cancelled && setBalance(w.balance)).catch(() => {});
    apiService
      .getFeStore()
      .then((s) => {
        if (cancelled) return;
        setPasses(s.ride_passes ?? 0);
        setPassesExpireAt(s.passes_expire_at ?? null);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [visible]);

  const route = options[Math.min(choice, Math.max(options.length - 1, 0))] ?? null;
  const ionsBlocked =
    !route || route.fare < MIN_DIAMOND_PAYMENT ? 'Mínimo Li⁺ 0.50' : balance !== null && balance < route.fare ? 'Saldo insuficiente' : null;
  const canPass = route?.scope === 'interna' && passes > 0;

  // Li⁺ primero; si no alcanza, efectivo. El pase solo si el pasajero lo elige.
  useEffect(() => {
    if (paymentPicked) return;
    setPayment(ionsBlocked ? 'efectivo' : 'diamantes');
  }, [ionsBlocked, paymentPicked]);
  useEffect(() => {
    if (payment === 'diamantes' && ionsBlocked) setPayment('efectivo');
    if (payment === 'pase' && !canPass) setPayment(ionsBlocked ? 'efectivo' : 'diamantes');
  }, [payment, ionsBlocked, canPass]);

  const confirm = async () => {
    if (!route || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      await onConfirm(route, payment);
      hapticSuccess();
    } catch (err) {
      hapticError();
      setError(err instanceof Error ? err.message : 'No se pudo pedir la moto.');
    } finally {
      setSubmitting(false);
    }
  };

  const accent = theme.colors.primary;
  const who = preferredDriver
    ? `Se lo pedimos primero a ${preferredDriver.name.split(' ')[0]}`
    : nearCount > 0
      ? `${nearCount} ${nearCount === 1 ? 'moto cerca' : 'motos cerca'} · ${totalCount} en total`
      : `${totalCount} ${totalCount === 1 ? 'moto conectada' : 'motos conectadas'}`;
  const payOptions: { key: UrgentPayment; label: string; sub: string; disabled: boolean }[] = [
    { key: 'diamantes', label: 'Li⁺ Iones', sub: ionsBlocked ?? (balance !== null ? `Saldo ${formatLi(balance)}` : 'Tu billetera'), disabled: Boolean(ionsBlocked) },
    { key: 'efectivo', label: 'Efectivo', sub: 'Al conductor', disabled: false },
    ...(canPass
      ? [
          {
            key: 'pase' as const,
            label: 'Pase',
            sub: `${passes} ${passes === 1 ? 'disponible' : 'disponibles'}${passesExpireAt ? ` · vence ${formatShortDate(passesExpireAt)}` : ''}`,
            disabled: false,
          },
        ]
      : []),
  ];

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={styles.root}>
        <Pressable style={styles.scrim} onPress={submitting ? undefined : onClose} accessibilityLabel="Cerrar" />
        <View style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
          <View style={styles.handle} />
          <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={styles.content}>
            <View style={styles.header}>
              <View style={styles.bolt}>
                <PulseRing size={44} color={accent} />
                <Icon name="flash" size={24} color={theme.colors.onPrimary} />
              </View>
              <View style={styles.flex}>
                <Text style={styles.title}>{preferredDriver ? `Pedir a ${preferredDriver.name.split(' ')[0]}` : 'Moto urgente'}</Text>
                <Text style={styles.subtitle}>{who}</Text>
              </View>
              {preferredDriver ? <Avatar name={preferredDriver.name} uri={preferredDriver.avatar_url} size={44} ringColor={theme.colors.gold} /> : null}
            </View>

            {route ? (
              <View style={styles.routeCard}>
                <Sheen delay={250} />
                <View style={styles.routeLine}>
                  <View style={styles.stops}>
                    <View style={[styles.stopDot, { backgroundColor: accent }]} />
                    <View style={styles.stopRail} />
                    <View style={[styles.stopDot, { backgroundColor: theme.colors.secondary }]} />
                  </View>
                  <View style={styles.flex}>
                    <Text style={styles.stopLabel}>Desde</Text>
                    <Text style={styles.stopName} numberOfLines={1}>{placeName(route.origin)}</Text>
                    <Text style={[styles.stopLabel, styles.stopGap]}>Hasta</Text>
                    <Text style={styles.stopName} numberOfLines={1}>{placeName(route.destination)}</Text>
                  </View>
                  {/* La tarifa se funde al cambiar de ruta o de pago. */}
                  <Animated.View key={`${choice}-${payment}`} entering={FadeIn.duration(160)} style={styles.fareBox}>
                    <Text style={styles.fare}>{payment === 'pase' ? 'Pase' : payment === 'diamantes' ? formatLi(route.fare) : formatUsd(route.fare)}</Text>
                    {payment !== 'pase' && bcv ? <Text style={styles.fareBs}>{formatBs(route.fare, bcv)}</Text> : null}
                    <Text style={styles.fareTime}>{route.minutes} min · llegas {arrivalTime(route.minutes)}</Text>
                  </Animated.View>
                </View>
              </View>
            ) : history === null ? (
              <ActivityIndicator color={accent} style={styles.loading} />
            ) : (
              <Text style={styles.empty}>No hay rutas disponibles por ahora.</Text>
            )}

            {options.length > 1 ? (
              <>
                <Text style={styles.section}>Otra ruta</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chips}>
                  {options.map((option, index) => {
                    const active = index === choice;
                    return (
                      <Pressable
                        key={`${option.origin}-${option.destination}`}
                        onPress={() => {
                          if (submitting || active) return;
                          hapticSelect();
                          setChoice(index);
                        }}
                        style={({ pressed }) => [styles.chip, active && styles.chipActive, pressed && styles.pressed]}
                        accessibilityRole="button"
                        accessibilityState={{ selected: active }}
                      >
                        <Text style={[styles.chipText, active && styles.chipTextActive]} numberOfLines={1}>
                          {placeName(option.origin)} → {placeName(option.destination)}
                        </Text>
                      </Pressable>
                    );
                  })}
                </ScrollView>
              </>
            ) : null}

            <Text style={styles.section}>Pago</Text>
            <View style={styles.payRow}>
              {payOptions.map((option) => {
                const active = payment === option.key;
                return (
                  <Pressable
                    key={option.key}
                    disabled={option.disabled || submitting}
                    onPress={() => {
                      if (!active) hapticSelect();
                      setPaymentPicked(true);
                      setPayment(option.key);
                    }}
                    style={({ pressed }) => [
                      styles.pay,
                      active && { borderColor: option.key === 'diamantes' ? theme.colors.diamond : accent, backgroundImage: theme.fx.tint(option.key === 'diamantes' ? theme.colors.diamond : accent) },
                      option.disabled && styles.payOff,
                      pressed && styles.pressed,
                    ]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: active, disabled: option.disabled }}
                  >
                    <Text style={[styles.payLabel, active && { color: theme.colors.textPrimary }]}>{option.label}</Text>
                    <Text style={styles.paySub} numberOfLines={1}>{option.sub}</Text>
                  </Pressable>
                );
              })}
            </View>
            {ionsBlocked === 'Saldo insuficiente' && onRecharge ? (
              <Pressable onPress={() => onRecharge('pago_movil')} style={styles.recharge} hitSlop={6} accessibilityRole="button">
                <Icon name="plus-circle-outline" size={16} color={theme.colors.diamond} />
                <Text style={styles.rechargeText}>Recargar iones para pagar con Li⁺</Text>
              </Pressable>
            ) : null}

            {error ? <Text style={styles.error}>{error}</Text> : null}

            <PressableScale
              variant="solid"
              style={[styles.confirm, (!route || submitting) && styles.confirmOff]}
              disabled={!route || submitting}
              onPress={confirm}
              accessibilityLabel="Pedir la moto ahora"
            >
              {submitting ? (
                <ActivityIndicator color={theme.colors.onPrimary} />
              ) : (
                <View style={styles.confirmInner}>
                  <Icon name="flash" size={18} color={theme.colors.onPrimary} />
                  <Text style={styles.confirmText}>Pedir ahora</Text>
                </View>
              )}
            </PressableScale>
            <Text style={styles.footnote}>Si no acepta en 60 s, se lo pasamos al siguiente conductor. No se cobra hasta llegar.</Text>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
};

const styles = themed(() => ({
  root: {
    flex: 1,
  },
  flex: {
    flex: 1,
  },
  scrim: {
    flex: 1,
    backgroundColor: theme.colors.scrim,
  },
  sheet: {
    maxHeight: '88%',
    paddingHorizontal: 20,
    paddingTop: 10,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    backgroundColor: theme.colors.surfaceSolid,
    backgroundImage: theme.fx.tint(theme.colors.primary),
    boxShadow: theme.glass.floating,
  },
  handle: {
    alignSelf: 'center',
    width: 44,
    height: 5,
    borderRadius: 3,
    backgroundColor: theme.colors.cardBorder,
    marginBottom: 12,
  },
  content: {
    gap: 12,
    paddingBottom: 4,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  bolt: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.primary,
    backgroundImage: theme.fx.gloss,
    boxShadow: theme.fx.glowOf(theme.colors.primary),
  },
  title: {
    fontFamily: theme.fonts.bold,
    fontSize: 20,
    color: theme.colors.textPrimary,
  },
  subtitle: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  routeCard: {
    padding: 16,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.sheen,
    overflow: 'hidden',
    boxShadow: theme.fx.cardGlow(theme.colors.primary),
  },
  routeLine: {
    flexDirection: 'row',
    gap: 12,
  },
  stops: {
    alignItems: 'center',
    paddingTop: 18,
    paddingBottom: 6,
  },
  stopDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
  },
  stopRail: {
    flex: 1,
    width: 2,
    marginVertical: 4,
    borderRadius: 1,
    backgroundImage: theme.fx.energy,
  },
  stopLabel: {
    fontFamily: theme.fonts.semibold,
    fontSize: 11,
    letterSpacing: 0.8,
    textTransform: 'uppercase',
    color: theme.colors.textMuted,
  },
  stopGap: {
    marginTop: 10,
  },
  stopName: {
    fontFamily: theme.fonts.bold,
    fontSize: 17,
    color: theme.colors.textPrimary,
    marginTop: 2,
  },
  fareBox: {
    alignItems: 'flex-end',
    justifyContent: 'center',
  },
  fare: {
    fontFamily: theme.fonts.bold,
    fontSize: 20,
    color: theme.colors.diamond,
  },
  fareBs: {
    fontFamily: theme.fonts.medium,
    fontVariant: ['tabular-nums'],
    fontSize: 12,
    color: theme.colors.textMuted,
    marginTop: 2,
  },
  fareTime: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    color: theme.colors.textSecondary,
    marginTop: 4,
  },
  loading: {
    paddingVertical: 28,
  },
  empty: {
    fontFamily: theme.fonts.regular,
    fontSize: 14,
    color: theme.colors.textSecondary,
    textAlign: 'center',
    paddingVertical: 20,
  },
  section: {
    fontFamily: theme.fonts.semibold,
    fontSize: 12,
    letterSpacing: 0.8,
    textTransform: 'uppercase',
    color: theme.colors.textMuted,
    marginTop: 2,
  },
  chips: {
    gap: 8,
    paddingRight: 4,
  },
  chip: {
    minHeight: 40,
    paddingHorizontal: 14,
    justifyContent: 'center',
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.surface,
  },
  chipActive: {
    borderColor: theme.colors.primary,
    backgroundColor: theme.colors.primarySoft,
  },
  chipText: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  chipTextActive: {
    color: theme.colors.textPrimary,
  },
  payRow: {
    flexDirection: 'row',
    gap: 8,
  },
  pay: {
    flex: 1,
    minHeight: 60,
    paddingHorizontal: 8,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.surface,
  },
  payOff: {
    opacity: 0.5,
  },
  payLabel: {
    fontFamily: theme.fonts.bold,
    fontSize: 14,
    color: theme.colors.textSecondary,
    textAlign: 'center',
  },
  paySub: {
    fontFamily: theme.fonts.regular,
    fontSize: 11,
    color: theme.colors.textMuted,
    marginTop: 2,
    textAlign: 'center',
  },
  recharge: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 36,
  },
  rechargeText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 13,
    color: theme.colors.diamond,
  },
  pressed: {
    opacity: 0.8,
    transform: [{ scale: 0.97 }],
  },
  error: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.error,
    textAlign: 'center',
  },
  confirm: {
    minHeight: 54,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.primary,
    backgroundImage: theme.fx.gloss,
    boxShadow: theme.fx.glowOf(theme.colors.primary),
    marginTop: 4,
  },
  confirmOff: {
    opacity: 0.6,
  },
  confirmInner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  confirmText: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.onPrimary,
  },
  footnote: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    lineHeight: 17,
    color: theme.colors.textMuted,
    textAlign: 'center',
  },
}));
