/**
 * AccountScreen.tsx — Perfil (boceto v3)
 *
 * Tu nivel como elemento químico, el progreso hacia el siguiente, la
 * apariencia de la app (claro, oscuro o automático) y el menú de cuenta.
 * El rol se muestra pero no se cambia aquí: para eso se cierra sesión.
 */

import React, { useState } from 'react';
import { View, Text, ScrollView, Pressable, Alert } from 'react-native';
import { Icon, IconName } from '../../components/ui/Icon';
import { VersionTag } from '../../components/ui/VersionTag';
import { IconChip, ScreenTitle } from '../../components/ui/Decor';
import { Orbiter, Reveal } from '../../components/ui/Motion';
import { theme, themed } from '../../constants/theme';
import { getPushStatus, openNotificationSettings, pushSupported, registerForPush } from '../../services/notifications';
import { Avatar } from '../../components/ui/Avatar';
import { RoleBadge, roleColors } from '../../components/ui/RoleBadge';
import { TAB_BAR_HEIGHT } from '../../components/nav/BottomTabBar';
import { ThemeMode, useThemeMode } from '../../theme/ThemeMode';
import { electronConfiguration, FALLBACK_LEVEL, levelProgress } from '../../utils/elements';
import type { AuthUser } from '../../services/auth';
import { apiService, type AccountSummary } from '../../services/api';
import { formatLi } from '../../services/rates';
import type { SessionRole } from '../../services/session';

interface MenuItem {
  icon: IconName;
  label: string;
  onPress: () => void;
  danger?: boolean;
}

interface Props {
  user: AuthUser;
  role: SessionRole;
  summary: AccountSummary | null;
  onOpenProfile: () => void;
  onEditPhoto: () => void;
  onOpenLevel: () => void;
  /** Solo para administradores. */
  onOpenAdmin?: () => void;
  onOpenLinks: () => void;
  onOpenRewards?: () => void;
  /** Solo conductores: las reseñas que les dejaron los pasajeros. */
  onOpenReviews?: () => void;
  onOpenTutorial: () => void;
  onOpenAbout: () => void;
  onSignOut: () => void;
  /** Cambiar entre modo pasajero y conductor (solo si la cuenta tiene los dos). */
  onSwitchMode?: () => void;
  /** Pasajero que aún no conduce: abre la postulación de conductor. */
  onApplyDriver?: () => void;
}

const APPEARANCE: { mode: ThemeMode; label: string; icon: IconName }[] = [
  { mode: 'light', label: 'Claro', icon: 'sun-outline' },
  { mode: 'dark', label: 'Oscuro', icon: 'moon-outline' },
  { mode: 'system', label: 'Auto', icon: 'smartphone-outline' },
];

export const AccountScreen: React.FC<Props> = ({
  user,
  role,
  summary,
  onOpenProfile,
  onEditPhoto,
  onOpenLevel,
  onOpenAdmin,
  onOpenLinks,
  onOpenRewards,
  onOpenReviews,
  onOpenTutorial,
  onOpenAbout,
  onSwitchMode,
  onApplyDriver,
  onSignOut,
}) => {
  const { mode, setMode } = useThemeMode();
  const [remindersChoice, setRemindersChoice] = useState<boolean | null>(null);
  const [busyItem, setBusyItem] = useState<'push' | 'reminders' | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const accent = roleColors(role).accent;
  const level = summary?.level ?? FALLBACK_LEVEL;
  const progress = levelProgress(level);
  const fullName = [user.name, user.last_name].filter(Boolean).join(' ');
  const missing = level.next_threshold ? level.next_threshold - level.fe_lifetime : 0;

  const confirmSignOut = () =>
    Alert.alert('Cerrar sesión', '¿Quieres cerrar tu sesión en este dispositivo?', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Cerrar sesión', style: 'destructive', onPress: onSignOut },
    ]);

  const manageNotifications = async () => {
    if (busyItem) return;
    setBusyItem('push');
    setActionError(null);
    try {
      const status = await getPushStatus();
      if (status === 'granted') {
        await registerForPush();
        Alert.alert('Notificaciones activadas', 'Te avisaremos de tus viajes y de tu billetera aunque tengas la app cerrada.');
      } else if (status === 'denied') {
        Alert.alert('Notificaciones desactivadas', 'Las desactivaste antes. Actívalas en los ajustes del teléfono: Notificaciones → LITHIO.', [
          { text: 'Ahora no', style: 'cancel' },
          { text: 'Abrir ajustes', onPress: openNotificationSettings },
        ]);
      } else if (await registerForPush()) {
        Alert.alert('Notificaciones activadas', 'Listo: te avisaremos de lo importante.');
      }
    } catch (error) {
      const msg = error instanceof Error ? error.message : 'No se pudieron actualizar las notificaciones.';
      setActionError(msg);
      Alert.alert('No se pudo cambiar', msg);
    } finally {
      setBusyItem(null);
    }
  };

  const remindersOn = remindersChoice ?? summary?.retention_push_enabled ?? true;
  const toggleReminders = () => {
    if (busyItem) return;
    const next = !remindersOn;
    setBusyItem('reminders');
    setActionError(null);
    apiService
      .setRetentionPush(next)
      .then(() => {
        setRemindersChoice(next);
        Alert.alert(
          next ? 'Recordatorios activados' : 'Recordatorios apagados',
          next
            ? 'Te avisaremos de vez en cuando para que no pierdas tu racha.'
            : 'Ya no te los enviaremos. Los avisos de tus viajes y tu billetera siguen activos.',
        );
      })
      .catch((error) => {
        const msg = error instanceof Error ? error.message : 'Revisa tu conexión e inténtalo de nuevo.';
        setActionError(msg);
        Alert.alert('No se pudo cambiar', msg);
      })
      .finally(() => setBusyItem(null));
  };

  const items: MenuItem[] = [
    ...(onSwitchMode
      ? [{ icon: 'swap-outline' as IconName, label: role === 'conductor' ? 'Cambiar a modo pasajero' : 'Cambiar a modo conductor', onPress: onSwitchMode }]
      : []),
    ...(onApplyDriver ? [{ icon: 'motorbike' as IconName, label: 'Quiero ser conductor', onPress: onApplyDriver }] : []),
    ...(onOpenAdmin ? [{ icon: 'shield-outline' as IconName, label: 'Administración', onPress: onOpenAdmin }] : []),
    { icon: 'credit-card-outline', label: 'Mis datos', onPress: onOpenProfile },
    ...(onOpenReviews ? [{ icon: 'star-outline' as IconName, label: 'Mis reseñas', onPress: onOpenReviews }] : []),
    { icon: 'people-outline', label: 'Enlaces', onPress: onOpenLinks },
    ...(onOpenRewards ? [{ icon: 'shopping-bag-outline' as IconName, label: 'Tienda de Fe', onPress: onOpenRewards }] : []),
    ...(pushSupported ? [{ icon: 'bell-outline' as IconName, label: 'Notificaciones', onPress: () => void manageNotifications() }] : []),
    ...(pushSupported ? [{ icon: 'flash-outline' as IconName, label: `Recordatorios: ${remindersOn ? 'activados' : 'apagados'}`, onPress: toggleReminders }] : []),
    { icon: 'book-open-outline', label: 'Cómo funciona LITHIO', onPress: onOpenTutorial },
    { icon: 'atom', label: '¿Qué es LITHIO?', onPress: onOpenAbout },
    { icon: 'log-out-outline', label: 'Cerrar sesión', onPress: confirmSignOut, danger: true },
  ];

  return (
    <ScrollView contentContainerStyle={[styles.scroll, { paddingBottom: TAB_BAR_HEIGHT + 56 }]} showsVerticalScrollIndicator={false}>
      <ScreenTitle>Perfil</ScreenTitle>

      <View style={styles.identity}>
        <Pressable onPress={onEditPhoto} accessibilityRole="button" accessibilityLabel="Cambiar foto de perfil" hitSlop={6}>
          <Avatar name={fullName} uri={user.avatar_url} size={72} ringColor={accent} />
          <View pointerEvents="none" style={styles.electron}>
            <Orbiter size={88} color={accent} period={7000} />
          </View>
          <View style={[styles.camera, { backgroundColor: accent }]}>
            <Icon name="camera-outline" size={14} color={theme.colors.bgDark} />
          </View>
        </Pressable>
        <View style={styles.flex}>
          <Text style={styles.name} numberOfLines={2}>{fullName}</Text>
          <View style={styles.badgeRow}>
            <RoleBadge role={role} />
            {levelBadge(level.z) ? (
              <View style={[styles.levelBadge, level.z >= 36 && { borderColor: theme.colors.gold }]}>
                <Text style={[styles.levelBadgeText, level.z >= 36 && { color: theme.colors.gold }]}>{levelBadge(level.z)}</Text>
              </View>
            ) : null}
          </View>
        </View>
      </View>

      <Pressable
        onPress={onOpenLevel}
        style={({ pressed }) => [styles.card, pressed && styles.itemPressed]}
        accessibilityRole="button"
        accessibilityLabel={`Nivel ${level.name}. Ver qué significan los niveles`}
      >
        <View style={styles.levelRow}>
          <Text style={styles.levelTitle}>Nivel {level.name}</Text>
          <Text style={[styles.config, { color: accent }]}>{electronConfiguration(level.z)}</Text>
        </View>
        <View style={styles.track}>
          <View style={[styles.fill, { width: `${Math.round(progress * 100)}%`, backgroundColor: accent, backgroundImage: theme.fx.gloss, boxShadow: `0 0 12px ${accent}99` }]} />
        </View>
        <View style={styles.levelHintRow}>
          <Text style={styles.levelHint}>
            {level.next_name ? `${missing} Fe para ${level.next_name} (${level.next_symbol})` : 'Nivel máximo de la tabla'}
          </Text>
          <Text style={[styles.levelLink, { color: accent }]}>Ver niveles ›</Text>
        </View>
        <View style={styles.stats}>
          <Stat value={String(summary?.trips_completed ?? '—')} label="Viajes" />
          <Stat value={formatLi(summary?.diamonds ?? 0)} label="Iones" color={theme.colors.diamond} />
          <Stat value={`Fe ${summary?.points ?? user.points}`} label="Hierro" color={theme.colors.gold} />
        </View>
      </Pressable>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Apariencia</Text>
        <View style={styles.segment} accessibilityRole="radiogroup">
          {APPEARANCE.map((option) => {
            const selected = option.mode === mode;
            return (
              <Pressable
                key={option.mode}
                onPress={() => setMode(option.mode)}
                style={[styles.segmentItem, selected && styles.segmentItemActive]}
                accessibilityRole="radio"
                accessibilityState={{ selected }}
                accessibilityLabel={`Apariencia ${option.label}`}
              >
                <Icon name={option.icon} size={16} color={selected ? theme.colors.textPrimary : theme.colors.textMuted} />
                <Text style={[styles.segmentText, selected && styles.segmentTextActive]}>{option.label}</Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      {actionError ? <Text style={styles.errorText}>{actionError}</Text> : null}

      <Reveal index={2} style={styles.menu}>
        {items.map((item, index) => (
          <Pressable
            key={item.label}
            onPress={item.onPress}
            style={({ pressed }) => [styles.item, index > 0 && styles.itemDivider, pressed && styles.itemPressed]}
            accessibilityRole="button"
          >
            <IconChip name={item.icon} size={36} color={item.danger ? theme.colors.error : accent} />
            <Text style={[styles.itemLabel, item.danger && { color: theme.colors.error }]}>{item.label}</Text>
            {!item.danger ? <Icon name="chevron-right-outline" size={22} color={theme.colors.textMuted} /> : null}
          </Pressable>
        ))}
      </Reveal>

      <Text style={styles.footnote}>
        {role === 'pasajero'
          ? '¿Quieres conducir? Cierra sesión y entra por "Soy Conductor".'
          : '¿Quieres viajar como pasajero? Cierra sesión y entra por "Soy Pasajero".'}
      </Text>
      <VersionTag />
    </ScrollView>
  );
};

const Stat: React.FC<{ value: string; label: string; color?: string }> = ({ value, label, color }) => (
  <View style={styles.stat}>
    <Text style={[styles.statValue, color ? { color } : null]}>{value}</Text>
    <Text style={styles.statLabel}>{label}</Text>
  </View>
);

/** Insignias de nivel: Litio (Z=3), gas noble (Z=10, Neón) y Leyenda (Z=36, Kriptón). */
function levelBadge(z: number): string | null {
  if (z >= 36) return '★ Leyenda LITHIO';
  if (z >= 10) return 'Gas noble';
  if (z >= 3) return 'Insignia Li';
  return null;
}

const styles = themed(() => ({
  scroll: {
    paddingHorizontal: 20,
    paddingTop: 12,
    gap: 18,
  },
  flex: {
    flex: 1,
  },
  electron: {
    position: 'absolute',
    left: -8,
    top: -8,
    width: 88,
    height: 88,
  },
  screenTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 26,
    color: theme.colors.textPrimary,
  },
  identity: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
  },
  name: {
    fontFamily: theme.fonts.bold,
    fontSize: 21,
    color: theme.colors.textPrimary,
  },
  badgeRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
    marginTop: 6,
  },
  levelBadge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.cardBorder,
  },
  levelBadgeText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 12,
    color: theme.colors.textSecondary,
  },
  camera: {
    position: 'absolute',
    right: 0,
    bottom: 0,
    width: 26,
    height: 26,
    borderRadius: 13,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: theme.colors.bgDark,
  },
  levelHintRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginTop: 8,
  },
  levelLink: {
    fontFamily: theme.fonts.semibold,
    fontSize: 13,
  },
  card: {
    padding: 18,
    borderRadius: theme.radius.xl,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
  },
  levelRow: {
    flexDirection: 'row',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    gap: 8,
  },
  levelTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.textPrimary,
  },
  config: {
    fontFamily: theme.fonts.mono,
    fontSize: 13,
  },
  track: {
    height: 8,
    borderRadius: 4,
    backgroundColor: theme.colors.surfaceAlt,
    overflow: 'hidden',
    marginTop: 12,
  },
  fill: {
    height: '100%',
    borderRadius: 4,
  },
  levelHint: {
    flex: 1,
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  stats: {
    flexDirection: 'row',
    marginTop: 16,
    paddingTop: 14,
    borderTopWidth: 1,
    borderTopColor: theme.colors.glassBorder,
  },
  stat: {
    flex: 1,
  },
  statValue: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.textPrimary,
  },
  statLabel: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    color: theme.colors.textMuted,
    marginTop: 2,
  },
  cardTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
    marginBottom: 12,
  },
  segment: {
    flexDirection: 'row',
    padding: 4,
    gap: 4,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surfaceAlt,
  },
  segmentItem: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 40,
    borderRadius: 10,
  },
  segmentItemActive: {
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
  },
  segmentText: {
    fontFamily: theme.fonts.medium,
    fontSize: 14,
    color: theme.colors.textMuted,
  },
  segmentTextActive: {
    fontFamily: theme.fonts.bold,
    color: theme.colors.textPrimary,
  },
  menu: {
    borderRadius: theme.radius.xl,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    overflow: 'hidden',
  },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    minHeight: 56,
    paddingHorizontal: 18,
  },
  itemDivider: {
    borderTopWidth: 1,
    borderTopColor: theme.colors.glassBorder,
  },
  itemPressed: {
    backgroundColor: theme.colors.glassHighlight,
  },
  itemLabel: {
    flex: 1,
    fontFamily: theme.fonts.semibold,
    fontSize: 16,
    color: theme.colors.textPrimary,
  },
  footnote: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    lineHeight: 18,
    color: theme.colors.textMuted,
    textAlign: 'center',
    paddingHorizontal: 12,
  },
  errorText: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.error,
    textAlign: 'center',
  },
}));
