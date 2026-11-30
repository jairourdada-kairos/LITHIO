/**
 * ZonePickerSheet.tsx — «¿Dónde estás?»: lista de zonas del campus
 *
 * La usan el pasajero («Estoy en: …») y el conductor («Espero en: …»).
 * Las zonas vienen del panel (/api/zones) y solo sirven para contar quién
 * está cerca; las tarifas siguen saliendo de las rutas. Sin GPS.
 */

import React from 'react';
import { Modal, View, Text, Pressable, ScrollView } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { theme, themed } from '../constants/theme';
import { Icon } from './ui/Icon';
import type { Zone } from '../types';

interface Props {
  visible: boolean;
  zones: Zone[];
  selected: string | null;
  accent: string;
  title: string;
  subtitle: string;
  /** Conductores disponibles por zona (solo el pasajero lo muestra). */
  counts?: Record<string, number>;
  onPick: (zone: string) => void;
  onClose: () => void;
}

export const ZonePickerSheet: React.FC<Props> = ({ visible, zones, selected, accent, title, subtitle, counts, onPick, onClose }) => {
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={styles.root}>
        <Pressable style={styles.scrim} onPress={onClose} accessibilityLabel="Cerrar" />
        <View style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
          <View style={styles.handle} />
          <View style={styles.header}>
            <View style={[styles.headerIcon, { backgroundColor: `${accent}22`, boxShadow: `0 0 18px ${accent}40` }]}>
              <Icon name="pin-outline" size={22} color={accent} />
            </View>
            <View style={styles.flex}>
              <Text style={styles.title}>{title}</Text>
              <Text style={styles.subtitle}>{subtitle}</Text>
            </View>
          </View>
          {zones.length === 0 ? (
            <Text style={styles.empty}>No se pudieron cargar las zonas. Revisa tu conexión e inténtalo de nuevo.</Text>
          ) : (
            <ScrollView style={styles.list} contentContainerStyle={styles.listContent} showsVerticalScrollIndicator={false}>
              {zones.map((zone) => {
                const active = zone.name === selected;
                const count = counts?.[zone.name] ?? 0;
                return (
                  <Pressable
                    key={zone.id}
                    onPress={() => onPick(zone.name)}
                    style={({ pressed }) => [
                      styles.row,
                      active && { borderColor: accent, backgroundImage: theme.fx.tint(accent) },
                      pressed && styles.pressed,
                    ]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: active }}
                    accessibilityLabel={counts ? `${zone.name}, ${count} conductores cerca` : zone.name}
                  >
                    <View style={[styles.dot, { backgroundColor: active ? accent : theme.colors.cardBorder }]} />
                    <Text style={[styles.rowText, active && { color: theme.colors.textPrimary }]} numberOfLines={2}>
                      {zone.name}
                    </Text>
                    {counts && count > 0 ? (
                      <View style={[styles.badge, { backgroundColor: `${theme.colors.success}22` }]}>
                        <Text style={[styles.badgeText, { color: theme.colors.success }]}>{count} 🏍️</Text>
                      </View>
                    ) : null}
                    {active ? <Icon name="checkmark-circle-2" size={20} color={accent} /> : null}
                  </Pressable>
                );
              })}
            </ScrollView>
          )}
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
    maxHeight: '78%',
    paddingHorizontal: 20,
    paddingTop: 10,
    borderTopLeftRadius: 28,
    borderTopRightRadius: 28,
    backgroundColor: theme.colors.surfaceSolid,
    boxShadow: theme.glass.floating,
  },
  handle: {
    alignSelf: 'center',
    width: 44,
    height: 5,
    borderRadius: 3,
    backgroundColor: theme.colors.cardBorder,
    marginBottom: 14,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    marginBottom: 14,
  },
  headerIcon: {
    width: 42,
    height: 42,
    borderRadius: 21,
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    fontFamily: theme.fonts.bold,
    fontSize: 18,
    color: theme.colors.textPrimary,
  },
  subtitle: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
    marginTop: 2,
  },
  list: {
    flexGrow: 0,
  },
  listContent: {
    gap: 8,
    paddingBottom: 4,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 52,
    paddingHorizontal: 14,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.sheen,
  },
  pressed: {
    opacity: 0.75,
  },
  dot: {
    width: 9,
    height: 9,
    borderRadius: 5,
  },
  rowText: {
    flex: 1,
    fontFamily: theme.fonts.medium,
    fontSize: 15,
    color: theme.colors.textSecondary,
  },
  badge: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: theme.radius.full,
  },
  badgeText: {
    fontFamily: theme.fonts.bold,
    fontSize: 12,
  },
  empty: {
    fontFamily: theme.fonts.regular,
    fontSize: 14,
    color: theme.colors.textSecondary,
    textAlign: 'center',
    paddingVertical: 24,
  },
}));
