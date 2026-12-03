/**
 * PassengerHome.tsx — Inicio del pasajero (boceto v3)
 *
 * Una tarjeta protagonista para viajar, tus saldos en una sola tarjeta y un
 * carrusel "Explora" con lo demás. Sin mapas: al pedir el viaje se eligen
 * ruta y conductor de confianza.
 *
 * Pedido en 2 toques (Innova): el chip «Estoy en: zona» cuenta las motos
 * cerca, «Urgente» abre la hoja con la ruta de siempre y la tarjeta del
 * favorito pide directo a ese conductor.
 */

import React, { useMemo, useState } from 'react';
import { View, Text, ScrollView, Pressable, RefreshControl, TextInput, Platform } from 'react-native';
import { Icon, IconName } from '../../components/ui/Icon';
import { Avatar } from '../../components/ui/Avatar';
import { PulseRing } from '../../components/brand/PulseRing';
import { LithiumAtom } from '../../components/brand/LithiumAtom';
import Animated, { Easing, FadeInDown, ReduceMotion } from 'react-native-reanimated';
import { theme, themed } from '../../constants/theme';
import { TopBar, greeting, greetingIcon } from '../../components/home/TopBar';
import { PressableScale } from '../../components/brand/PressableScale';
import { InspectionReminder } from '../../components/InspectionReminder';
import { SectionLabel } from '../../components/ui/Decor';
import { ElementTile } from '../../components/brand/ElementTile';
import { MotoTrack, Sheen } from '../../components/ui/Motion';
import { TAB_BAR_HEIGHT } from '../../components/nav/BottomTabBar';
import type { AuthUser } from '../../services/auth';
import type { AccountSummary } from '../../services/api';
import type { Driver, PresetRoute, Ride } from '../../types';
import { formatLi, formatUsd } from '../../services/rates';
import { arrivalTime, placeName } from '../../utils/text';

interface Props {
  user: AuthUser;
  summary: AccountSummary | null;
  /** null: todavía no se sabe. */
  availableDrivers: number | null;
  /** Conductores disponibles en la zona del pasajero. */
  nearDrivers: number;
  zone: string | null;
  onPickZone: () => void;
  /** Conductor favorito (con su estado actual), si tiene uno. */
  favorite: Driver | null;
  /** Abre la hoja Urgente; con conductor, «Pedir a Ana». */
  onUrgent: (preferred?: Driver) => void;
  routes: PresetRoute[];
  activeRide: Ride | null;
  linksCount: number | null;
  quizAnswered: boolean | null;
  refreshing: boolean;
  onRefresh: () => void;
  onRequestTrip: (options?: { route?: PresetRoute; scheduled?: boolean }) => void;
  onOpenActiveRide: () => void;
  onOpenWallet: () => void;
  onOpenProfile: () => void;
  onOpenQuiz: () => void;
  onOpenLinks: () => void;
  onOpenRewards: () => void;
  onOpenAbout: () => void;
  onProtectStreak: () => void;
  onRecharge?: (amount?: number) => void;
  /** Solo para quien aún no conduce: abre su postulación (recordatorio de la cita). */
  onOpenDriverApplication?: () => void;
}

const STATUS_LABEL: Record<string, string> = {
  solicitado: 'Esperando que el conductor acepte',
  aceptado: 'Tu conductor aceptó el viaje',
  en_camino: 'Tu conductor va en camino',
  en_curso: 'Viaje en curso',
  completado: 'Viaje completado · califícalo',
};

/** Hasta dónde llegó la moto en la pista según el estado del viaje. */
const RIDE_PROGRESS: Record<string, number> = { solicitado: 0, aceptado: 0.2, en_camino: 0.45, en_curso: 0.75, completado: 1 };

const EASE_OUT = Easing.bezier(0.23, 1, 0.32, 1);
const enter = (index: number) =>
  FadeInDown.duration(320).delay(index * 50).easing(EASE_OUT).reduceMotion(ReduceMotion.System);

/** Texto para comparar: minúsculas y sin tildes. */
const fold = (text: string) => text.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();

export const PassengerHome: React.FC<Props> = ({
  user,
  summary,
  availableDrivers,
  nearDrivers,
  zone,
  onPickZone,
  favorite,
  onUrgent,
  routes,
  activeRide,
  linksCount,
  quizAnswered,
  refreshing,
  onRefresh,
  onRequestTrip,
  onOpenActiveRide,
  onOpenWallet,
  onOpenProfile,
  onOpenQuiz,
  onOpenLinks,
  onOpenRewards,
  onOpenAbout,
  onProtectStreak,
  onRecharge,
  onOpenDriverApplication,
}) => {
  const greetLabel = greeting().replace(/,$/, '');
  const firstName = user.name.split(' ')[0];
  const suggested = [...routes].sort((a, b) => Number(b.popular) - Number(a.popular)).slice(0, 2);
  // Buscador «¿A dónde vas?»: filtra las rutas al escribir (sin tildes ni mayúsculas).
  const [query, setQuery] = useState('');
  const [searchFocused, setSearchFocused] = useState(false);
  const matches = useMemo(() => {
    const q = fold(query);
    if (!q) return null;
    return routes
      .filter((r) => fold(`${r.origin} ${r.destination} ${placeName(r.origin)} ${placeName(r.destination)}`).includes(q))
      .slice(0, 5);
  }, [query, routes]);
  const shown = matches ?? suggested;
  const diamonds = summary?.diamonds ?? 0;
  const points = summary?.points ?? user.points;
  const streak = summary?.streak;
  const hasStreak = Boolean(streak && streak.weeks > 0);
  const comeback = Boolean(streak && streak.weeks === 0 && streak.best > 0);
  // Barra hacia la siguiente meta: la mejor marca, o una semana más si ya la igualó (máximo 8 tramos).
  const streakGoal = streak ? Math.min(Math.max(streak.best, streak.weeks + 1, 4), 8) : 0;

  return (
    <ScrollView
      contentContainerStyle={[styles.scroll, { paddingBottom: TAB_BAR_HEIGHT + 56 }]}
      showsVerticalScrollIndicator={false}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.colors.primary} />}
    >
      <TopBar name={user.name} avatarUrl={user.avatar_url} accent={theme.colors.primary} onPressAvatar={onOpenProfile} />

      <Animated.View entering={enter(0)}>
        <View style={styles.helloRow}>
          <Icon name={greetingIcon()} size={15} color={theme.colors.gold} />
          <Text style={styles.hello}>{greetLabel}</Text>
        </View>
        <Text style={styles.name}>
          ¿A dónde vamos hoy, <Text style={styles.nameHighlight}>{firstName}</Text>?
        </Text>
      </Animated.View>

      {summary && diamonds < 1 && !activeRide ? (
        <Animated.View entering={enter(1)} style={styles.rechargeCard}>
          <Sheen delay={300} />
          <View style={styles.rechargeBadge}>
            <Text style={styles.rechargeBadgeText}>Li⁺</Text>
          </View>
          <View style={styles.flex}>
            <Text style={styles.rechargeTitle}>Ten tu saldo listo</Text>
            <Text style={styles.rechargeSub}>
              Tu saldo: {formatLi(diamonds)} · recarga una vez y pide tu moto en 2 toques
            </Text>
          </View>
          <PressableScale
            variant="solid"
            accent={theme.colors.diamond}
            style={styles.rechargeBtn}
            onPress={() => onRecharge?.()}
            accessibilityLabel="Recargar saldo Li⁺"
          >
            <Text style={styles.rechargeBtnText}>Recargar</Text>
          </PressableScale>
        </Animated.View>
      ) : null}

      {onOpenDriverApplication ? <InspectionReminder onPress={onOpenDriverApplication} /> : null}

      {activeRide ? (
        <Animated.View entering={enter(1)}>
          <PressableScale variant="glass" style={styles.activeRide} onPress={onOpenActiveRide} accessibilityLabel="Ver mi viaje en curso">
            <View style={styles.liveDot} />
            <View style={styles.flex}>
              <Text style={styles.activeTitle}>{STATUS_LABEL[activeRide.status] || 'Viaje activo'}</Text>
              <Text style={styles.activeRoute} numberOfLines={1}>
                {placeName(activeRide.origin)} → {placeName(activeRide.destination)}
              </Text>
              <MotoTrack color={theme.colors.primary} progress={RIDE_PROGRESS[activeRide.status] ?? 0.1} style={styles.rideTrack} />
            </View>
            <Icon name="chevron-right-outline" size={24} color={theme.colors.primary} />
          </PressableScale>
        </Animated.View>
      ) : null}

      {streak && comeback ? (
        <Animated.View entering={enter(1)} style={styles.comeback} accessibilityRole="text">
          <View style={styles.comebackIcon}>
            <Icon name="flash-outline" size={22} color={theme.colors.textSecondary} />
          </View>
          <View style={styles.flex}>
            <Text style={styles.streakTitle}>Tu mejor racha: {streak.best} {streak.best === 1 ? 'semana' : 'semanas'}</Text>
            <Text style={styles.streakCaption}>Un viaje esta semana y empiezas otra.</Text>
          </View>
        </Animated.View>
      ) : null}

      {streak && hasStreak ? (
        <Animated.View entering={enter(1)} style={styles.streak}>
          <View style={styles.streakIcon}>
            <Icon name={streak.protected_this_week ? 'shield' : 'flash-outline'} size={22} color={theme.colors.gold} />
          </View>
          <View style={styles.flex}>
            <Text style={styles.streakTitle}>
              Racha de {streak.weeks} {streak.weeks === 1 ? 'semana' : 'semanas'}
            </Text>
            <Text style={styles.streakCaption}>
              {streak.active_this_week
                ? 'Ya viajaste esta semana.'
                : streak.protected_this_week
                  ? 'Protegida con tu comodín esta semana.'
                  : 'Viaja antes del domingo para mantenerla.'}
            </Text>
            <View
              style={styles.streakBar}
              accessibilityRole="progressbar"
              accessibilityLabel={`${streak.weeks} de ${streakGoal} semanas`}
            >
              {Array.from({ length: streakGoal }, (_, week) => (
                <View key={week} style={[styles.streakStep, week < streak.weeks && styles.streakStepDone]} />
              ))}
            </View>
            {streak.freeze.available ? (
              <PressableScale
                variant="plain"
                style={[styles.freeze, points < streak.freeze.cost && styles.freezeOff]}
                disabled={points < streak.freeze.cost}
                onPress={onProtectStreak}
                accessibilityLabel={`Proteger la racha con un comodín por ${streak.freeze.cost} Fe`}
              >
                <Icon name="shield-outline" size={16} color={theme.colors.gold} />
                <Text style={styles.freezeText}>
                  {points < streak.freeze.cost
                    ? `Comodín: te faltan ${streak.freeze.cost - points} Fe`
                    : `Usar comodín · ${streak.freeze.cost} Fe`}
                </Text>
              </PressableScale>
            ) : null}
          </View>
        </Animated.View>
      ) : null}

      <Animated.View entering={enter(2)} style={styles.hero}>
        <Sheen delay={500} />
        {/* Órbitas decorativas: el átomo de la marca, sin cargar la tarjeta */}
        <View style={styles.watermark} pointerEvents="none" importantForAccessibility="no-hide-descendants" accessibilityElementsHidden>
          {[0, 60, -60].map((tilt) => (
            <View key={tilt} style={[styles.watermarkOrbit, { transform: [{ rotate: `${tilt}deg` }, { scaleY: 0.36 }] }]} />
          ))}
        </View>
        <View style={styles.heroEdge} pointerEvents="none" />

        <Text style={styles.heroTitle}>Elige tu ruta</Text>
        <Pressable
          onPress={onPickZone}
          style={({ pressed }) => [styles.zoneChip, pressed && styles.pressed]}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel={zone ? `Estoy en ${zone}. Cambiar zona` : 'Elegir dónde estoy'}
        >
          <Icon name="pin" size={15} color={theme.colors.primary} />
          <Text style={styles.zoneChipText} numberOfLines={1}>
            {zone ? (
              <>
                <Text style={styles.zoneChipLabel}>Estoy en: </Text>
                {zone}
              </>
            ) : (
              '¿Dónde estás? Elige tu zona'
            )}
          </Text>
          <Icon name="chevron-down-outline" size={16} color={theme.colors.primary} />
        </Pressable>
        {availableDrivers !== null ? (
          <View style={styles.live} accessibilityLiveRegion="polite">
            <View style={styles.liveMark}>
              {availableDrivers > 0 ? <PulseRing size={8} color={theme.colors.success} /> : null}
              <View style={[styles.liveCore, availableDrivers === 0 && styles.liveCoreOff]} />
            </View>
            <Text style={styles.liveText}>
              {availableDrivers === 0 ? (
                'Sin conductores conectados ahora'
              ) : zone ? (
                <>
                  <Text style={[styles.liveStrong, nearDrivers > 0 && { color: theme.colors.success }]}>{nearDrivers} cerca de ti</Text>
                  {` · ${availableDrivers} en total`}
                </>
              ) : (
                `${availableDrivers} ${availableDrivers === 1 ? 'conductor disponible' : 'conductores disponibles'} ahora`
              )}
            </Text>
          </View>
        ) : null}
        {availableDrivers === 0 ? (
          <View style={styles.emptyBox} accessibilityRole="text">
            <Icon name="moon-outline" size={20} color={theme.colors.textSecondary} />
            <Text style={styles.emptyText}>
              Ahora no hay conductores cerca. Te avisamos aquí cuando se conecte uno, o programa tu viaje y lo recibirán al conectarse.
            </Text>
          </View>
        ) : null}
        <View style={[styles.search, searchFocused && styles.searchFocused]}>
          <Icon name="search-outline" size={19} color={searchFocused ? theme.colors.primary : theme.colors.textMuted} />
          <TextInput
            value={query}
            onChangeText={setQuery}
            onFocus={() => setSearchFocused(true)}
            onBlur={() => setSearchFocused(false)}
            placeholder="¿A dónde vas? Busca tu ruta"
            placeholderTextColor={theme.colors.textMuted}
            style={styles.searchInput}
            autoCorrect={false}
            returnKeyType="search"
            onSubmitEditing={() => (matches && matches.length === 1 ? onRequestTrip({ route: matches[0] }) : undefined)}
            accessibilityLabel="Buscar ruta por origen o destino"
          />
          {query ? (
            <Pressable onPress={() => setQuery('')} hitSlop={10} accessibilityRole="button" accessibilityLabel="Borrar búsqueda">
              <Icon name="close-circle" size={18} color={theme.colors.textMuted} />
            </Pressable>
          ) : null}
        </View>
        {matches && matches.length === 0 ? (
          <Pressable onPress={() => onRequestTrip()} style={styles.noMatch} accessibilityRole="button">
            <Text style={styles.noMatchText}>No hay rutas con «{query.trim()}». </Text>
            <Text style={styles.noMatchLink}>Ver todas</Text>
          </Pressable>
        ) : null}
        <View style={styles.suggestions}>
          {shown.map((route, index) => (
            <Pressable
              key={route.id}
              onPress={() => onRequestTrip({ route })}
              style={({ pressed }) => [styles.suggestion, pressed && styles.pressed]}
              accessibilityRole="button"
              accessibilityLabel={`${route.origin} a ${route.destination}, ${route.estimated_minutes} minutos, ${route.fare_usd} dólares`}
            >
              <View style={[styles.dot, { backgroundColor: index === 0 ? theme.colors.primary : theme.colors.secondary }]} />
              <View style={styles.flex}>
                <Text style={styles.suggestionText} numberOfLines={2}>
                  {placeName(route.origin)} → {placeName(route.destination)}
                </Text>
                <Text style={styles.suggestionTime}>{route.estimated_minutes} min · llegas {arrivalTime(route.estimated_minutes)}</Text>
              </View>
              <View style={styles.fareChip}>
                <Text style={styles.suggestionFare}>{formatUsd(route.fare_usd)}</Text>
              </View>
            </Pressable>
          ))}
        </View>
        <View style={styles.actions}>
          {availableDrivers === 0 ? (
            <PressableScale
              variant="solid"
              containerStyle={styles.flex}
              style={styles.primaryButton}
              onPress={() => onRequestTrip({ scheduled: true })}
              accessibilityLabel="Programar un viaje"
            >
              <View style={styles.buttonInner}>
                <Icon name="calendar-outline" size={18} color={theme.colors.onPrimary} />
                <Text style={styles.primaryButtonText}>Programar</Text>
              </View>
            </PressableScale>
          ) : (
            <PressableScale
              variant="solid"
              containerStyle={styles.flex}
              style={styles.primaryButton}
              onPress={() => onUrgent()}
              accessibilityLabel="Pedir una moto urgente"
            >
              <View style={styles.buttonInner}>
                <Icon name="flash" size={18} color={theme.colors.onPrimary} />
                <Text style={styles.primaryButtonText}>Urgente</Text>
              </View>
            </PressableScale>
          )}
          <PressableScale
            variant="glass"
            containerStyle={styles.flex}
            style={styles.secondaryButton}
            onPress={() => onRequestTrip()}
            accessibilityLabel="Elegir ruta y conductor"
          >
            <View style={styles.buttonInner}>
              <Icon name="people-outline" size={18} color={theme.colors.primary} />
              <Text style={styles.secondaryButtonText}>Elegir moto</Text>
            </View>
          </PressableScale>
        </View>
        {availableDrivers !== 0 ? (
          <Pressable
            onPress={() => onRequestTrip({ scheduled: true })}
            style={styles.scheduleLink}
            hitSlop={8}
            accessibilityRole="button"
          >
            <Icon name="calendar-outline" size={16} color={theme.colors.primary} />
            <Text style={styles.scheduleText}>Programar para después</Text>
          </Pressable>
        ) : null}
      </Animated.View>

      {favorite ? (
        <Animated.View entering={enter(3)} style={[styles.favorite, favorite.is_available && styles.favoriteOn]}>
          <View style={styles.favoriteRow}>
            <View>
              <Avatar name={favorite.name} uri={favorite.avatar_url} size={52} ringColor={theme.colors.gold} />
              <View style={styles.favoriteStar}>
                <Icon name="star" size={12} color={theme.colors.bgDark} />
              </View>
            </View>
            <View style={styles.flex}>
              <Text style={styles.favoriteLabel}>Tu conductor favorito</Text>
              <Text style={styles.favoriteName} numberOfLines={1}>{favorite.name}</Text>
              <View style={styles.favoriteStatus}>
                <View style={[styles.liveCore, !favorite.is_available && styles.liveCoreOff]} />
                <Text style={styles.favoriteStatusText} numberOfLines={1}>
                  {favorite.is_available ? `Disponible${favorite.zone ? ` · ${favorite.zone}` : ''}` : 'No está disponible ahora'}
                </Text>
              </View>
            </View>
          </View>
          <PressableScale
            variant="solid"
            accent={theme.colors.gold}
            style={[styles.favoriteButton, !favorite.is_available && styles.favoriteButtonAlt]}
            disabled={!favorite.is_available && !availableDrivers}
            onPress={() => (favorite.is_available ? onUrgent(favorite) : onUrgent())}
            accessibilityLabel={favorite.is_available ? `Pedir a ${favorite.name}` : 'Pedir otra moto urgente'}
          >
            <View style={styles.buttonInner}>
              <Icon name={favorite.is_available ? 'star' : 'flash'} size={17} color={favorite.is_available ? theme.colors.bgDark : theme.colors.gold} />
              <Text style={[styles.favoriteButtonText, !favorite.is_available && { color: theme.colors.gold }]}>
                {favorite.is_available
                  ? `Pedir a ${favorite.name.split(' ')[0]}`
                  : availableDrivers
                    ? 'Urgente con otra moto'
                    : 'Sin motos por ahora'}
              </Text>
            </View>
          </PressableScale>
        </Animated.View>
      ) : null}

      <Animated.View entering={enter(4)}>
        <PressableScale variant="glass" style={styles.energy} onPress={onOpenWallet} accessibilityLabel="Abrir billetera">
          {/* Los saldos como casillas de la tabla periódica: Li (3) y Fe (26). */}
          <View style={[styles.flex, styles.energyCell]}>
            <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
              <ElementTile z={3} symbol="Li" size={40} accent={theme.colors.diamond} />
            </View>
            <View style={styles.flex}>
              <Text style={styles.energyLabel}>Iones</Text>
              <Text style={[styles.energyValue, { color: theme.colors.diamond }]} numberOfLines={1} adjustsFontSizeToFit>{formatLi(diamonds)}</Text>
            </View>
          </View>
          <View style={styles.divider} />
          <View style={[styles.flex, styles.energyCell, styles.energyRight]}>
            <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
              <ElementTile z={26} symbol="Fe" size={40} accent={theme.colors.gold} />
            </View>
            <View style={styles.flex}>
              <Text style={styles.energyLabel}>Hierro</Text>
              <Text style={[styles.energyValue, { color: theme.colors.gold }]} numberOfLines={1} adjustsFontSizeToFit>{points}</Text>
            </View>
          </View>
          <Icon name="chevron-right-outline" size={22} color={theme.colors.textMuted} />
        </PressableScale>
      </Animated.View>

      <Animated.View entering={enter(5)}>
        <SectionLabel style={styles.sectionTitle}>Explora</SectionLabel>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.carousel}>
          <ExploreCard
            icon="droplet-outline"
            tint={theme.colors.primary}
            title="Reacción del día"
            caption={quizAnswered ? 'Respondida · vuelve mañana' : '+10 Fe si aciertas'}
            onPress={onOpenQuiz}
          />
          <ExploreCard
            icon="people-outline"
            tint={theme.colors.secondary}
            title="Tus enlaces"
            caption={linksCount === null ? 'Amigos de viaje' : `${linksCount} ${linksCount === 1 ? 'enlace' : 'enlaces'}`}
            onPress={onOpenLinks}
          />
          <ExploreCard
            icon="book-open-outline"
            tint={theme.colors.gold}
            title="Pasar con 20"
            caption="Carrera gratis por tu 20"
            onPress={onOpenRewards}
          />
          <PressableScale variant="glass" style={[styles.exploreCard, { borderColor: theme.colors.glassBorder }]} onPress={onOpenAbout}>
            <LithiumAtom size={40} animated={false} />
            <Text style={styles.exploreTitle}>¿Qué es LITHIO?</Text>
            <Text style={styles.exploreCaption}>Nuestro manifiesto</Text>
          </PressableScale>
        </ScrollView>
      </Animated.View>
    </ScrollView>
  );
};

const ExploreCard: React.FC<{ icon: IconName; tint: string; title: string; caption: string; onPress: () => void }> = ({
  icon,
  tint,
  title,
  caption,
  onPress,
}) => (
  <PressableScale
    style={[styles.exploreCard, { backgroundImage: theme.fx.tint(tint), borderColor: `${tint}2E` }]}
    onPress={onPress}
    accessibilityLabel={title}
  >
    <View style={[styles.exploreIcon, { backgroundColor: `${tint}22` }]}>
      <Icon name={icon} size={22} color={tint} />
    </View>
    <Text style={styles.exploreTitle}>{title}</Text>
    <Text style={styles.exploreCaption}>{caption}</Text>
  </PressableScale>
);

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
  streak: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 14,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: `${theme.colors.gold}2E`,
    backgroundImage: theme.fx.tint(theme.colors.gold),
    boxShadow: theme.fx.cardGlow(theme.colors.gold),
  },
  streakIcon: {
    boxShadow: `0 0 18px ${theme.colors.gold}59`,
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: `${theme.colors.gold}22`,
  },
  freeze: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 44,
    marginTop: 10,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: `${theme.colors.gold}66`,
    backgroundColor: theme.colors.goldSoft,
  },
  freezeOff: {
    opacity: 0.7,
  },
  freezeText: {
    fontFamily: theme.fonts.bold,
    fontSize: 14,
    color: theme.colors.gold,
  },
  streakBar: {
    flexDirection: 'row',
    gap: 4,
    marginTop: 8,
  },
  streakStep: {
    flex: 1,
    height: 5,
    borderRadius: 3,
    backgroundColor: `${theme.colors.gold}2E`,
  },
  streakStepDone: {
    backgroundColor: theme.colors.gold,
    boxShadow: `0 0 8px ${theme.colors.gold}80`,
  },
  comeback: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 14,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.cardBorder,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.sheen,
  },
  comebackIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.cardElevated,
  },
  streakTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  streakCaption: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  helloRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  hello: {
    fontFamily: theme.fonts.regular,
    fontSize: 14,
    color: theme.colors.textMuted,
  },
  name: {
    fontFamily: theme.fonts.bold,
    fontSize: 28,
    lineHeight: 34,
    color: theme.colors.textPrimary,
    letterSpacing: -0.6,
    marginTop: 2,
  },
  nameHighlight: {
    color: theme.colors.primary,
  },
  rechargeCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 14,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.tint(theme.colors.diamond),
    borderWidth: 1,
    borderColor: `${theme.colors.diamond}44`,
    boxShadow: theme.fx.cardGlow(theme.colors.diamond),
    overflow: 'hidden',
  },
  rechargeBadge: {
    width: 42,
    height: 42,
    borderRadius: 21,
    backgroundColor: `${theme.colors.diamond}24`,
    borderWidth: 1,
    borderColor: `${theme.colors.diamond}66`,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rechargeBadgeText: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.diamond,
  },
  rechargeTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  rechargeSub: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    lineHeight: 17,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  rechargeBtn: {
    paddingHorizontal: 14,
    minHeight: 38,
    borderRadius: theme.radius.full,
    backgroundColor: theme.colors.diamond,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rechargeBtnText: {
    fontFamily: theme.fonts.bold,
    fontSize: 13,
    color: theme.colors.bgDark,
  },
  activeRide: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 16,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
    backgroundColor: theme.colors.primarySoft,
  },
  liveDot: {
    width: 10,
    height: 10,
    borderRadius: 5,
    backgroundColor: theme.colors.primary,
  },
  activeTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  activeRoute: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  hero: {
    padding: 20,
    borderRadius: theme.radius.xl,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.tint(theme.colors.primary),
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    overflow: 'hidden',
    boxShadow: theme.fx.cardGlow(theme.colors.primary),
  },
  heroEdge: {
    position: 'absolute',
    top: 0,
    left: 28,
    right: 28,
    height: 1.5,
    backgroundImage: theme.fx.energy,
  },
  watermark: {
    position: 'absolute',
    right: -70,
    top: -96,
    width: 250,
    height: 250,
    opacity: 0.55,
  },
  watermarkOrbit: {
    position: 'absolute',
    width: 250,
    height: 250,
    borderRadius: 125,
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
  },
  heroTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 21,
    color: theme.colors.textPrimary,
  },
  search: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 14,
    minHeight: 46,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.glassBgStrong,
    marginTop: 4,
  },
  searchFocused: {
    borderColor: theme.colors.primary,
    boxShadow: theme.glass.focusRing(theme.colors.primary),
  },
  searchInput: {
    flex: 1,
    minWidth: 0,
    fontFamily: theme.fonts.regular,
    fontSize: 15,
    color: theme.colors.textPrimary,
    paddingVertical: 10,
    ...(Platform.OS === 'web' ? ({ outlineStyle: 'none' } as object) : null),
  },
  noMatch: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
  },
  noMatchText: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  noMatchLink: {
    fontFamily: theme.fonts.semibold,
    fontSize: 13,
    color: theme.colors.primary,
  },
  suggestions: {
    marginTop: 14,
    marginBottom: 18,
    gap: 8,
  },
  suggestion: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 52,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.glassBg,
  },
  dot: {
    width: 9,
    height: 9,
    borderRadius: 5,
  },
  live: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginTop: 6,
  },
  liveMark: {
    width: 8,
    height: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  liveCore: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: theme.colors.success,
  },
  liveCoreOff: {
    backgroundColor: theme.colors.textMuted,
  },
  liveText: {
    flex: 1,
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  suggestionTime: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    color: theme.colors.textMuted,
    marginTop: 1,
  },
  suggestionText: {
    fontFamily: theme.fonts.medium,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  suggestionFare: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.primary,
  },
  primaryButton: {
    backgroundImage: theme.fx.gloss,
    boxShadow: theme.fx.glowOf(theme.colors.primary),
    minHeight: 52,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.primary,
  },
  primaryButtonText: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.onPrimary,
  },
  actions: {
    flexDirection: 'row',
    gap: 10,
  },
  buttonInner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  secondaryButton: {
    minHeight: 52,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
    backgroundColor: theme.colors.primarySoft,
  },
  secondaryButtonText: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.primary,
  },
  zoneChip: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    maxWidth: '100%',
    minHeight: 36,
    marginTop: 10,
    paddingHorizontal: 12,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
    backgroundColor: theme.colors.primarySoft,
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
  liveStrong: {
    fontFamily: theme.fonts.bold,
    color: theme.colors.textPrimary,
  },
  emptyBox: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: 10,
    marginTop: 12,
    padding: 12,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.surface,
  },
  emptyText: {
    flex: 1,
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    lineHeight: 19,
    color: theme.colors.textSecondary,
  },
  favorite: {
    gap: 14,
    padding: 16,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: `${theme.colors.gold}2E`,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.tint(theme.colors.gold),
  },
  favoriteOn: {
    boxShadow: theme.fx.cardGlow(theme.colors.gold),
    borderColor: `${theme.colors.gold}59`,
  },
  favoriteRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
  },
  favoriteStar: {
    position: 'absolute',
    right: -2,
    bottom: -2,
    width: 20,
    height: 20,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.gold,
    borderWidth: 2,
    borderColor: theme.colors.surfaceSolid,
  },
  favoriteLabel: {
    fontFamily: theme.fonts.semibold,
    fontSize: 11,
    letterSpacing: 0.8,
    textTransform: 'uppercase',
    color: theme.colors.gold,
  },
  favoriteName: {
    fontFamily: theme.fonts.bold,
    fontSize: 17,
    color: theme.colors.textPrimary,
    marginTop: 2,
  },
  favoriteStatus: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 4,
  },
  favoriteStatusText: {
    flex: 1,
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  favoriteButton: {
    minHeight: 48,
    borderRadius: theme.radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.gold,
    backgroundImage: theme.fx.gloss,
    boxShadow: theme.fx.glowOf(theme.colors.gold),
  },
  favoriteButtonAlt: {
    backgroundColor: theme.colors.goldSoft,
    backgroundImage: 'none',
    boxShadow: 'none',
    borderWidth: 1,
    borderColor: `${theme.colors.gold}66`,
  },
  favoriteButtonText: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.bgDark,
  },
  scheduleLink: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 44,
    marginTop: 6,
  },
  scheduleText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.primary,
  },
  energy: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    paddingVertical: 16,
    paddingHorizontal: 18,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
  },
  energyCell: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  fareChip: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: theme.radius.full,
    backgroundColor: theme.colors.primarySoft,
    borderWidth: 1,
    borderColor: theme.colors.primaryLine,
  },
  energyRight: {
    paddingLeft: 2,
  },
  divider: {
    width: 1,
    height: 34,
    backgroundColor: theme.colors.glassBorder,
  },
  energyLabel: {
    fontFamily: theme.fonts.semibold,
    fontSize: 12,
    color: theme.colors.textMuted,
    textTransform: 'uppercase', // etiqueta pequeña en mayúsculas espaciadas, igual que en el detalle del viaje
    letterSpacing: 0.8,
  },
  energyValue: {
    fontFamily: theme.fonts.bold,
    fontSize: 18,
    marginTop: 2,
  },
  sectionTitle: {
    marginBottom: 12,
  },
  rideTrack: {
    marginTop: 6,
  },
  carousel: {
    gap: 12,
    paddingRight: 20,
  },
  exploreCard: {
    width: 148,
    minHeight: 132,
    padding: 14,
    gap: 8,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
  },
  exploreIcon: {
    width: 40,
    height: 40,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  exploreTitle: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  exploreCaption: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
}));
