/**
 * DriverHome.tsx — Inicio del conductor (boceto v3)
 *
 * Estado de conexión con un botón grande, el viaje en curso, una bandeja
 * compacta de solicitudes (cada una se abre en la hoja inferior) y las
 * ganancias en iones con acceso al taller aliado.
 */

import React, { useEffect, useState } from 'react';
import { ElementWatermark } from '../../components/ui/Accents';
import { View, Text, ScrollView, RefreshControl, ActivityIndicator, Pressable } from 'react-native';
import { Icon } from '../../components/ui/Icon';
import { theme, themed } from '../../constants/theme';
import { TopBar, greeting, greetingIcon } from '../../components/home/TopBar';
import { PressableScale } from '../../components/brand/PressableScale';
import { PulseRing } from '../../components/brand/PulseRing';
import { Reveal, Sheen } from '../../components/ui/Motion';
import { OrbitDecor } from '../../components/ui/Decor';
import { hapticTap } from '../../services/haptics';
import { ActiveRideCard } from '../../components/ActiveRideCard';
import { TAB_BAR_HEIGHT } from '../../components/nav/BottomTabBar';
import type { AuthUser } from '../../services/auth';
import type { AccountSummary, DemandHours } from '../../services/api';
import { DemandHoursCard } from '../../components/driver/DemandHoursCard';
import type { Ride, RideStatus } from '../../types';
import { formatLi, formatUsd } from '../../services/rates';
import { placeName } from '../../utils/text';

interface Props {
  user: AuthUser;
  summary: AccountSummary | null;
  demandHours: DemandHours | null;
  isAvailable: boolean;
  togglingAvailability: boolean;
  connected: boolean;
  activeRide: Ride | null;
  requests: Ride[];
  refreshing: boolean;
  onRefresh: () => void;
  onToggleAvailability: () => void;
  /** Zona donde espera («Parque Tecnológico»); null si aún no la eligió. */
  zone: string | null;
  onChangeZone: () => void;
  onOpenRequest: (ride: Ride) => void;
  onUpdateActiveRide: (status: RideStatus) => void;
  onDismissCompleted: () => void;
  onOpenWallet: () => void;
  onOpenProfile: () => void;
}

/** Minutos desde que se conectó; se reinicia al desconectarse. */
function useOnlineMinutes(online: boolean): number {
  const [since, setSince] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    setSince(online ? Date.now() : null);
    if (!online) return;
    const id = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(id);
  }, [online]);
  return since === null ? 0 : Math.floor((now - since) / 60_000);
}

/** 45 → "45 min"; 75 → "1 h 15 min". */
const formatDuration = (minutes: number) =>
  minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h${minutes % 60 ? ` ${minutes % 60} min` : ''}`;

export const DriverHome: React.FC<Props> = ({
  user,
  summary,
  demandHours,
  isAvailable,
  togglingAvailability,
  connected,
  activeRide,
  requests,
  refreshing,
  onRefresh,
  onToggleAvailability,
  zone,
  onChangeZone,
  onOpenRequest,
  onUpdateActiveRide,
  onDismissCompleted,
  onOpenWallet,
  onOpenProfile,
}) => {
  const online = isAvailable && !activeRide;
  const onlineFor = useOnlineMinutes(online);
  const statusColor = activeRide ? theme.colors.warning : online ? theme.colors.success : theme.colors.textMuted;

  return (
    <ScrollView
      contentContainerStyle={[styles.scroll, { paddingBottom: TAB_BAR_HEIGHT + 56 }]}
      showsVerticalScrollIndicator={false}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.colors.secondary} />}
    >
      <TopBar name={user.name} avatarUrl={user.avatar_url} accent={theme.colors.secondary} onPressAvatar={onOpenProfile} />

      <View>
        <View style={styles.helloRow}>
          <Icon name={greetingIcon()} size={15} color={theme.colors.gold} />
          <Text style={styles.hello}>{greeting()}</Text>
        </View>
        <Text style={styles.name}>{user.name.split(' ')[0]}</Text>
      </View>

      {activeRide ? (
        <View>
          <Text style={styles.sectionTitle}>Viaje en curso</Text>
          <ActiveRideCard
            ride={activeRide}
            role="conductor"
            onUpdateStatus={onUpdateActiveRide}
            onOpenReview={() => {}}
            onCancel={() => onUpdateActiveRide('cancelado')}
          />
          {activeRide.status === 'completado' ? (
            <PressableScale variant="solid" accent={theme.colors.secondary} style={styles.doneButton} onPress={onDismissCompleted}>
              <Text style={styles.doneText}>Listo, volver a recibir solicitudes</Text>
            </PressableScale>
          ) : null}
        </View>
      ) : (
        <Reveal index={1}>
        <View style={[styles.statusCard, online && { backgroundImage: theme.fx.tint(theme.colors.success), borderColor: `${theme.colors.success}40` }]}>
          <OrbitDecor color={online ? theme.colors.success : theme.colors.secondary} />
          <ElementWatermark symbol="Li" z={3} mass="6,94" color={online ? theme.colors.success : theme.colors.secondary} size={104} />
          {/* Un brillo cruza la tarjeta al ponerse en línea (la key lo repite en cada cambio) */}
          <Sheen key={online ? 'on' : 'off'} delay={150} />
          <View style={styles.powerWrap}>
          {online ? <PulseRing size={88} color={theme.colors.success} scale={1.5} style={styles.powerPulse} /> : null}
          <PressableScale variant="glass" accent={theme.colors.secondary}
            onPress={() => {
              hapticTap();
              onToggleAvailability();
            }}
            disabled={togglingAvailability}
            accessibilityLabel={online ? 'Desconectarme' : 'Conectarme'}
            style={[
              styles.power,
              online
                ? { backgroundColor: theme.colors.success, backgroundImage: theme.fx.gloss, boxShadow: `0 0 0 8px ${theme.colors.success}24, 0 0 0 18px ${theme.colors.success}12, 0 14px 40px ${theme.colors.success}66` }
                : { backgroundColor: theme.colors.surfaceAlt, borderColor: theme.colors.cardBorder },
            ]}
          >
            {togglingAvailability ? (
              <ActivityIndicator color={online ? theme.colors.onAccent : theme.colors.textSecondary} />
            ) : (
              <Icon name="power-outline" size={36} color={online ? theme.colors.onAccent : theme.colors.textSecondary} />
            )}
          </PressableScale>
          </View>
          <Text style={[styles.statusTitle, { color: statusColor }]}>{online ? (onlineFor > 0 ? `Conectado · ${formatDuration(onlineFor)}` : 'Conectado') : 'Desconectado'}</Text>
          <Text style={styles.statusBody}>
            {online
              ? 'Los pasajeros pueden elegirte. Las solicitudes aparecerán aquí.'
              : 'Toca el botón para aparecer en el directorio y recibir solicitudes.'}
          </Text>
          <Pressable
            onPress={onChangeZone}
            style={({ pressed }) => [styles.zoneChip, online && styles.zoneChipOn, pressed && styles.pressed]}
            hitSlop={4}
            accessibilityRole="button"
            accessibilityLabel={zone ? `Espero en ${zone}. Cambiar zona` : 'Elegir dónde espero'}
          >
            <Icon name="pin" size={15} color={online ? theme.colors.success : theme.colors.secondary} />
            <Text style={styles.zoneChipText} numberOfLines={1}>
              {zone ? (
                <>
                  <Text style={styles.zoneChipLabel}>Espero en: </Text>
                  {zone}
                </>
              ) : (
                'Elige dónde esperas'
              )}
            </Text>
            <Icon name="chevron-down-outline" size={16} color={online ? theme.colors.success : theme.colors.secondary} />
          </Pressable>
          {!connected ? <Text style={styles.offline}>Reconectando con el servidor…</Text> : null}
        </View>
        </Reveal>
      )}

      {requests.length > 0 ? (
        <View>
          <Text style={styles.sectionTitle}>Solicitudes pendientes</Text>
          <View style={styles.list}>
            {requests.map((ride, index) => (
              <Reveal key={ride.id} index={index}>
              <Pressable
                onPress={() => onOpenRequest(ride)}
                style={({ pressed }) => [styles.requestRow, index > 0 && styles.rowDivider, pressed && styles.pressed]}
                accessibilityRole="button"
                accessibilityLabel={`Ver solicitud de ${ride.passenger_name}`}
              >
                <View style={styles.flex}>
                  <Text style={styles.requestName} numberOfLines={1}>
                    {ride.is_urgent ? <Text style={styles.urgentTag}>⚡ Urgente · </Text> : null}
                    {ride.passenger_name || 'Pasajero'}
                  </Text>
                  <Text style={styles.requestRoute} numberOfLines={1}>{placeName(ride.origin)} → {placeName(ride.destination)}</Text>
                </View>
                <Text style={styles.requestFare}>
                  {ride.payment_method === 'diamantes' || ride.payment_method === 'pase' ? formatLi(ride.fare_amount) : formatUsd(ride.fare_amount)}
                </Text>
                <Icon name="chevron-right-outline" size={22} color={theme.colors.textMuted} />
              </Pressable>
              </Reveal>
            ))}
          </View>
        </View>
      ) : null}

      <Reveal index={2} style={styles.quickRow}>
        <PressableScale variant="glass" accent={theme.colors.secondary} containerStyle={styles.flex} style={styles.quick} onPress={onOpenWallet} accessibilityLabel="Ver ganancias">
          <Icon name="credit-card-outline" size={24} color={theme.colors.diamond} />
          <Text style={styles.quickValue} numberOfLines={1}>{formatLi(summary?.diamonds ?? 0)}</Text>
          <Text style={styles.quickLabel} numberOfLines={2}>Ganancias</Text>
        </PressableScale>
        <PressableScale variant="glass" accent={theme.colors.secondary} containerStyle={styles.flex} style={styles.quick} onPress={onOpenWallet} accessibilityLabel="Taller aliado">
          <Icon name="settings-2-outline" size={24} color={theme.colors.secondary} />
          <Text style={styles.quickValue} numberOfLines={1}>Taller</Text>
          <Text style={styles.quickLabel} numberOfLines={2}>Canjea servicios</Text>
        </PressableScale>
        <View style={[styles.quick, styles.flex]}>
          <Icon name="star-outline" size={24} color={theme.colors.gold} />
          <Text style={styles.quickValue} numberOfLines={1}>{summary?.rating_avg ? summary.rating_avg.toFixed(2) : 'Nuevo'}</Text>
          <Text style={styles.quickLabel} numberOfLines={2}>{summary?.trips_completed ?? 0} viajes</Text>
        </View>
      </Reveal>

      <Reveal index={3}>
        <DemandHoursCard data={demandHours} />
      </Reveal>
    </ScrollView>
  );
};

const styles = themed(() => ({
  scroll: {
    paddingHorizontal: 20,
    paddingTop: 4,
    gap: 20,
  },
  flex: {
    flex: 1,
  },
  pressed: {
    opacity: 0.8,
    transform: [{ scale: 0.97 }],
  },
  helloRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  hello: {
    fontFamily: theme.fonts.regular,
    fontSize: 15,
    color: theme.colors.textSecondary,
  },
  name: {
    fontFamily: theme.fonts.bold,
    fontSize: 30,
    color: theme.colors.textPrimary,
    letterSpacing: -0.5,
  },
  statusCard: {
    alignItems: 'center',
    paddingVertical: 26,
    paddingHorizontal: 20,
    borderRadius: theme.radius.xl,
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    boxShadow: theme.glow.soft,
    backgroundImage: theme.fx.sheen,
    overflow: 'hidden',
  },
  powerWrap: {
    alignSelf: 'center',
    width: 88,
  },
  powerPulse: {
    top: 10,
    left: 0,
  },
  power: {
    width: 88,
    height: 88,
    borderRadius: 44,
    borderWidth: 1,
    borderColor: 'transparent',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 10,
    marginBottom: 30,
  },
  statusTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 20,
  },
  statusBody: {
    fontFamily: theme.fonts.regular,
    fontSize: 14,
    lineHeight: 20,
    color: theme.colors.textSecondary,
    textAlign: 'center',
    marginTop: 6,
    maxWidth: 280,
  },
  offline: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.warning,
    marginTop: 8,
  },
  sectionTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 17,
    color: theme.colors.textPrimary,
    marginBottom: 12,
  },
  doneButton: {
    marginTop: 12,
    minHeight: 52,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.secondarySoft,
    borderWidth: 1,
    borderColor: theme.colors.secondaryLine,
  },
  doneText: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.secondary,
  },
  list: {
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
    borderWidth: 1,
    borderColor: theme.colors.secondaryLine,
    overflow: 'hidden',
  },
  requestRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 16,
    minHeight: 64,
  },
  rowDivider: {
    borderTopWidth: 1,
    borderTopColor: theme.colors.glassBorder,
  },
  requestName: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  requestRoute: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  requestFare: {
    fontVariant: ['tabular-nums'],
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.secondary,
  },
  // Las tres tarjetas miden lo mismo: la fila las estira al alto de la más alta
  // y cada una llena su espacio (también la de calificación, que no se toca).
  quickRow: {
    flexDirection: 'row',
    alignItems: 'stretch',
    gap: 10,
  },
  quick: {
    flexGrow: 1,
    alignItems: 'flex-start',
    gap: 6,
    padding: 14,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
  },
  quickValue: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.textPrimary,
  },
  quickLabel: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    lineHeight: 16,
    // Siempre reserva dos líneas: los textos de las tres tarjetas quedan alineados.
    minHeight: 32,
    color: theme.colors.textMuted,
  },
  zoneChip: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    alignSelf: 'center',
    maxWidth: '100%',
    minHeight: 40,
    marginTop: 14,
    paddingHorizontal: 14,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: `${theme.colors.secondary}59`,
    backgroundColor: `${theme.colors.secondary}1A`,
  },
  zoneChipOn: {
    borderColor: `${theme.colors.success}66`,
    backgroundColor: `${theme.colors.success}1A`,
  },
  zoneChipText: {
    flexShrink: 1,
    fontFamily: theme.fonts.bold,
    fontSize: 14,
    color: theme.colors.textPrimary,
  },
  zoneChipLabel: {
    fontFamily: theme.fonts.medium,
    color: theme.colors.textSecondary,
  },
  urgentTag: {
    fontFamily: theme.fonts.bold,
    color: theme.colors.warning,
  },
}));
