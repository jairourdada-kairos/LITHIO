/**
 * RidesListScreen.tsx — Historial y viajes agendados de la sesión
 */

import React, { useCallback, useEffect, useState } from 'react';
import { View, Text, FlatList, RefreshControl, Pressable } from 'react-native';
import { Icon } from '../../components/ui/Icon';
import { theme, themed } from '../../constants/theme';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { PrimaryButton } from '../../components/brand/PrimaryButton';
import { Reveal, SkeletonCard } from '../../components/ui/Motion';
import { EmptyState } from '../../components/ui/Decor';
import { TAB_BAR_HEIGHT } from '../../components/nav/BottomTabBar';
import { apiService } from '../../services/api';
import type { SessionRole } from '../../services/session';
import type { Ride } from '../../types';
import { formatUsd } from '../../services/rates';
import { placeName } from '../../utils/text';

interface Props {
  scope: 'history' | 'scheduled';
  role: SessionRole;
  /** Cambia cuando hay que recargar (p. ej. tras un cambio de estado). */
  reloadKey: number;
  onPrimaryAction?: () => void;
  /** Oculta el encabezado cuando la lista va dentro de otra pantalla. */
  hideHeader?: boolean;
  /** Abre el detalle de un viaje. */
  onOpenRide?: (rideId: number) => void;
}

// Función (no constante) para leer la paleta activa.
export const statusInfo = (): Record<string, { label: string; color: string }> => ({
  solicitado: { label: 'Pendiente', color: theme.colors.warning },
  aceptado: { label: 'Aceptado', color: theme.colors.primary },
  en_camino: { label: 'En camino', color: theme.colors.primary },
  en_curso: { label: 'En curso', color: theme.colors.secondary },
  completado: { label: 'Completado', color: theme.colors.success },
  cancelado: { label: 'Cancelado', color: theme.colors.error },
  rechazado: { label: 'Rechazado', color: theme.colors.error },
});

function formatDate(ride: Ride) {
  if (ride.is_scheduled && ride.scheduled_time) return ride.scheduled_time;
  const date = new Date(ride.created_at);
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleDateString('es-VE', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}

export const RidesListScreen: React.FC<Props> = ({ scope, role, reloadKey, onPrimaryAction, hideHeader, onOpenRide }) => {
  const [rides, setRides] = useState<Ride[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      setRides(await apiService.getMyRides(scope, role));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudieron cargar los viajes.');
    } finally {
      setRefreshing(false);
    }
  }, [scope, role]);

  useEffect(() => {
    void load();
  }, [load, reloadKey]);

  const title = scope === 'history' ? 'Historial' : 'Viajes agendados';
  const counterpart = (ride: Ride) => (role === 'pasajero' ? ride.driver_name : ride.passenger_name);

  return (
    <View style={styles.root}>
      {hideHeader ? null : <ScreenHeader title={title} />}
      {rides === null && !error ? (
        <View style={styles.skeletons}>
          <SkeletonCard />
          <SkeletonCard />
          <SkeletonCard />
        </View>
      ) : (
        <FlatList showsVerticalScrollIndicator={false}
          data={rides || []}
          keyExtractor={(ride) => String(ride.id)}
          contentContainerStyle={[styles.list, { paddingBottom: TAB_BAR_HEIGHT + 64 }]}
          refreshControl={<RefreshControl refreshing={refreshing} onRefresh={load} tintColor={theme.colors.primary} />}
          ListEmptyComponent={
            <EmptyState
              text={
                error ||
                (scope === 'history'
                  ? 'Aún no tienes viajes terminados.'
                  : role === 'pasajero'
                    ? 'No tienes viajes agendados por ahora.'
                    : 'No tienes viajes programados aceptados ni pendientes.')
              }
            >
              {scope === 'scheduled' && role === 'pasajero' && onPrimaryAction ? (
                <PrimaryButton label="Agendar un viaje" onPress={onPrimaryAction} style={styles.emptyButton} />
              ) : null}
            </EmptyState>
          }
          renderItem={({ item, index }) => {
            const status = statusInfo()[item.status] || { label: item.status, color: theme.colors.textMuted };
            return (
              <Reveal index={Math.min(index, 8)}>
              <Pressable
                onPress={() => onOpenRide?.(item.id)}
                disabled={!onOpenRide}
                style={({ pressed }) => [styles.card, pressed && { opacity: 0.8 }]}
                accessibilityRole="button"
                accessibilityHint="Abre el detalle del viaje"
              >
                <View style={[styles.statusStripe, { backgroundColor: status.color }]} pointerEvents="none" />
                <View style={styles.cardTop}>
                  <Text style={styles.date}>{formatDate(item)}</Text>
                  <Text style={[styles.status, { color: status.color, borderColor: `${status.color}66` }]}>
                    {status.label}
                  </Text>
                </View>
                <View style={styles.route}>
                  <View style={styles.stops}>
                    <View style={[styles.dot, { backgroundColor: theme.colors.primary }]} />
                    <View style={styles.line} />
                    <View style={[styles.dot, { backgroundColor: theme.colors.secondary }]} />
                  </View>
                  <View style={styles.places}>
                    <Text style={styles.place} numberOfLines={1}>{placeName(item.origin)}</Text>
                    <Text style={styles.place} numberOfLines={1}>{placeName(item.destination)}</Text>
                  </View>
                  <Text style={styles.fare}>{formatUsd(item.fare_amount)}</Text>
                </View>
                <View style={styles.cardBottom}>
                  <Text style={styles.person}>
                    {role === 'pasajero' ? 'Conductor' : 'Pasajero'}: {counterpart(item) || '—'}
                  </Text>
                  {item.has_receipt ? (
                    <Icon name="file-text-outline" size={18} color={theme.colors.success} accessibilityLabel="Con comprobante" />
                  ) : null}
                  {onOpenRide ? <Icon name="chevron-right-outline" size={20} color={theme.colors.textMuted} /> : null}
                </View>
              </Pressable>
              </Reveal>
            );
          }}
        />
      )}
    </View>
  );
};

const styles = themed(() => ({
  cardBottom: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  root: {
    flex: 1,
  },
  skeletons: {
    gap: 12,
    paddingHorizontal: 20,
    paddingTop: 12,
  },
  list: {
    paddingHorizontal: 20,
    gap: 12,
    flexGrow: 1,
  },
  empty: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 14,
    paddingVertical: 80,
  },
  emptyText: {
    fontFamily: theme.fonts.regular,
    fontSize: 15,
    lineHeight: 22,
    color: theme.colors.textSecondary,
    textAlign: 'center',
    maxWidth: 280,
  },
  emptyButton: {
    alignSelf: 'stretch',
    marginTop: 6,
  },
  card: {
    gap: 10,
    padding: 16,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.glassBg,
    overflow: 'hidden',
  },
  statusStripe: {
    position: 'absolute',
    left: 0,
    top: 0,
    bottom: 0,
    width: 3,
  },
  cardTop: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  date: {
    fontFamily: theme.fonts.medium,
    fontVariant: ['tabular-nums'],
    fontSize: 12,
    color: theme.colors.textMuted,
  },
  status: {
    fontFamily: theme.fonts.semibold,
    fontSize: 12,
    borderWidth: 1,
    borderRadius: theme.radius.full,
    paddingHorizontal: 8,
    paddingVertical: 2,
    overflow: 'hidden',
  },
  route: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  stops: {
    alignItems: 'center',
  },
  dot: {
    width: 9,
    height: 9,
    borderRadius: 5,
  },
  line: {
    width: 2,
    height: 12,
    backgroundColor: theme.colors.cardBorder,
  },
  places: {
    flex: 1,
    gap: 4,
  },
  place: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.textPrimary,
  },
  fare: {
    fontVariant: ['tabular-nums'],
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.textPrimary,
  },
  person: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
}));
