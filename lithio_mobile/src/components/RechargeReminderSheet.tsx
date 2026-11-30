/**
 * RechargeReminderSheet.tsx — Recordatorio amigable para recargar Li⁺
 *
 * Se muestra como máximo una vez al día al pasajero con saldo bajo (< Li⁺ 1)
 * para invitarlo a recargar una sola vez y pedir su moto en 2 toques.
 */

import React, { useEffect, useState } from 'react';
import { Modal, View, Text, Pressable, ScrollView } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { theme, themed } from '../constants/theme';
import { PressableScale } from './brand/PressableScale';
import { OrbitDecor } from './ui/Decor';
import { Sheen } from './ui/Motion';
import { formatBs, formatLi, useBcvRate } from '../services/rates';

interface Props {
  visible: boolean;
  balance: number;
  onClose: () => void;
  onRecharge: (amount: number) => void;
}

const PRESET_AMOUNTS = [3, 5, 10] as const;
const STEPS = [
  { num: '1', label: 'Recarga' },
  { num: '2', label: 'Pide en 2 toques' },
  { num: '3', label: 'Pagas solo' },
] as const;

export const RechargeReminderSheet: React.FC<Props> = ({ visible, balance, onClose, onRecharge }) => {
  const insets = useSafeAreaInsets();
  const bcv = useBcvRate();
  const [selected, setSelected] = useState<number>(5);

  useEffect(() => {
    if (visible) setSelected(5);
  }, [visible]);

  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <View style={styles.root}>
        <Pressable style={styles.scrim} onPress={onClose} accessibilityLabel="Cerrar" />
        <View style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
          <View style={styles.handle} />
          <ScrollView showsVerticalScrollIndicator={false} contentContainerStyle={styles.content}>
            {/* Ilustración ligera con órbitas del átomo */}
            <View style={styles.heroBanner}>
              <OrbitDecor color={theme.colors.diamond} />
              <Sheen delay={200} />
              <View style={styles.atomBadge}>
                <Text style={styles.atomBadgeText}>Li⁺</Text>
              </View>
              <Text style={styles.balanceTag}>Tu saldo: {formatLi(balance)}</Text>
            </View>

            <Text style={styles.title}>Viaja sin pasar por el banco</Text>
            <Text style={styles.body}>
              Con saldo Li⁺ pides tu moto en 2 toques y pagas al instante. Recarga una vez por Pago Móvil o Binance Pay y olvídate de transferir en cada viaje.
            </Text>

            {/* Tres pasos cortos en fila */}
            <View style={styles.stepsRow}>
              {STEPS.map((step, index) => (
                <React.Fragment key={step.num}>
                  <View style={styles.stepCard}>
                    <View style={styles.stepNum}>
                      <Text style={styles.stepNumText}>{step.num}</Text>
                    </View>
                    <Text style={styles.stepLabel}>{step.label}</Text>
                  </View>
                  {index < STEPS.length - 1 ? <Text style={styles.stepArrow}>→</Text> : null}
                </React.Fragment>
              ))}
            </View>

            {/* Tres montos rápidos */}
            <View style={styles.amountsRow} accessibilityRole="radiogroup">
              {PRESET_AMOUNTS.map((amount) => {
                const active = selected === amount;
                const recommended = amount === 5;
                return (
                  <PressableScale
                    key={amount}
                    variant="glass"
                    accent={theme.colors.diamond}
                    containerStyle={styles.flex}
                    style={[styles.amountCard, active && styles.amountCardActive]}
                    onPress={() => setSelected(amount)}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: active }}
                  >
                    {recommended ? (
                      <View style={styles.recPill}>
                        <Text style={styles.recPillText}>Recomendado</Text>
                      </View>
                    ) : null}
                    <Text style={[styles.amountText, active && styles.amountTextActive]}>{formatLi(amount)}</Text>
                    {bcv ? <Text style={styles.amountBs}>{formatBs(amount, bcv)}</Text> : null}
                  </PressableScale>
                );
              })}
            </View>

            {/* Botones simétricos */}
            <View style={styles.buttonsRow}>
              <PressableScale
                variant="glass"
                containerStyle={styles.flex}
                style={styles.laterBtn}
                onPress={onClose}
                accessibilityLabel="Más tarde"
              >
                <Text style={styles.laterBtnText}>Más tarde</Text>
              </PressableScale>
              <PressableScale
                variant="solid"
                accent={theme.colors.diamond}
                containerStyle={styles.flex}
                style={styles.rechargeBtn}
                onPress={() => onRecharge(selected)}
                accessibilityLabel={`Recargar ${formatLi(selected)}`}
              >
                <Text style={styles.rechargeBtnText}>Recargar {formatLi(selected)}</Text>
              </PressableScale>
            </View>

            <Text style={styles.footer}>1 Li⁺ = 1 USD · La recarga la aprueba el administrador.</Text>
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
    backgroundColor: theme.colors.bgDark,
    borderTopLeftRadius: theme.radius.xl,
    borderTopRightRadius: theme.radius.xl,
    borderTopWidth: 1,
    borderColor: theme.colors.glassBorder,
    paddingHorizontal: 20,
    paddingTop: 10,
  },
  handle: {
    alignSelf: 'center',
    width: 40,
    height: 4,
    borderRadius: 2,
    backgroundColor: theme.colors.cardBorder,
    marginBottom: 14,
  },
  content: {
    gap: 14,
    paddingBottom: 8,
  },
  heroBanner: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 18,
    borderRadius: theme.radius.xl,
    backgroundColor: theme.colors.surface,
    backgroundImage: theme.fx.tint(theme.colors.diamond),
    borderWidth: 1,
    borderColor: `${theme.colors.diamond}44`,
    overflow: 'hidden',
  },
  atomBadge: {
    width: 52,
    height: 52,
    borderRadius: 26,
    backgroundColor: `${theme.colors.diamond}24`,
    borderWidth: 1.5,
    borderColor: theme.colors.diamond,
    alignItems: 'center',
    justifyContent: 'center',
    boxShadow: theme.fx.glowOf(theme.colors.diamond),
  },
  atomBadgeText: {
    fontFamily: theme.fonts.bold,
    fontSize: 20,
    color: theme.colors.diamond,
  },
  balanceTag: {
    fontFamily: theme.fonts.mono,
    fontSize: 12,
    color: theme.colors.textSecondary,
  },
  title: {
    fontFamily: theme.fonts.bold,
    fontSize: 21,
    color: theme.colors.textPrimary,
    textAlign: 'center',
  },
  body: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    lineHeight: 19,
    color: theme.colors.textSecondary,
    textAlign: 'center',
  },
  stepsRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  stepCard: {
    flex: 1,
    minHeight: 72,
    paddingVertical: 10,
    paddingHorizontal: 6,
    borderRadius: theme.radius.md,
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  stepNum: {
    width: 22,
    height: 22,
    borderRadius: 11,
    backgroundColor: `${theme.colors.diamond}26`,
    alignItems: 'center',
    justifyContent: 'center',
  },
  stepNumText: {
    fontFamily: theme.fonts.bold,
    fontSize: 12,
    color: theme.colors.diamond,
  },
  stepLabel: {
    fontFamily: theme.fonts.semibold,
    fontSize: 11,
    color: theme.colors.textPrimary,
    textAlign: 'center',
  },
  stepArrow: {
    fontFamily: theme.fonts.bold,
    fontSize: 14,
    color: theme.colors.textMuted,
  },
  amountsRow: {
    flexDirection: 'row',
    gap: 8,
  },
  amountCard: {
    minHeight: 82,
    paddingVertical: 12,
    paddingHorizontal: 6,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    borderWidth: 1.5,
    borderColor: theme.colors.glassBorder,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 4,
  },
  amountCardActive: {
    borderColor: theme.colors.diamond,
    backgroundImage: theme.fx.tint(theme.colors.diamond),
  },
  recPill: {
    paddingHorizontal: 7,
    paddingVertical: 2,
    borderRadius: theme.radius.full,
    backgroundColor: `${theme.colors.diamond}29`,
  },
  recPillText: {
    fontFamily: theme.fonts.bold,
    fontSize: 10,
    color: theme.colors.diamond,
  },
  amountText: {
    fontFamily: theme.fonts.bold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  amountTextActive: {
    color: theme.colors.diamond,
  },
  amountBs: {
    fontFamily: theme.fonts.mono,
    fontSize: 11,
    color: theme.colors.textMuted,
  },
  buttonsRow: {
    flexDirection: 'row',
    gap: 10,
    marginTop: 2,
  },
  laterBtn: {
    minHeight: 48,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    alignItems: 'center',
    justifyContent: 'center',
  },
  laterBtnText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.textSecondary,
  },
  rechargeBtn: {
    minHeight: 48,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.diamond,
    alignItems: 'center',
    justifyContent: 'center',
  },
  rechargeBtnText: {
    fontFamily: theme.fonts.bold,
    fontSize: 14,
    color: theme.colors.bgDark,
  },
  footer: {
    fontFamily: theme.fonts.regular,
    fontSize: 11,
    color: theme.colors.textMuted,
    textAlign: 'center',
  },
}));
