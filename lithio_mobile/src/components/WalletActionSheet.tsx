/**
 * WalletActionSheet.tsx — Recargar, enviar, donar, retirar y taller
 *
 * Una sola hoja para las acciones de la billetera. Recargas, donaciones por
 * Pago Móvil, retiros y canjes del taller quedan "En revisión" hasta que el
 * administrador los aprueba; envíos y donaciones con iones se aplican al
 * instante. Recargas y donaciones por Pago Móvil muestran los datos del Pago
 * Móvil del administrador y llevan la captura del pago.
 */

import React, { useEffect, useState } from 'react';
import { Modal, View, Text, Pressable, ScrollView, KeyboardAvoidingView, Platform, Alert, Image, Linking } from 'react-native';
import { Icon, IconName } from './ui/Icon';
import { ProgressTrack } from './ui/ProgressTrack';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { theme, themed } from '../constants/theme';
import { FormField } from './FormField';
import { PrimaryButton } from './brand/PrimaryButton';
import { apiService, BinancePayDestination, LinkPerson, PagoMovilDestination, TopupMethod, WorkshopItem } from '../services/api';
import { photoFormValue, pickDocumentPhoto } from '../services/avatar';
import { formatBs, formatLi, useBcvRate } from '../services/rates';
import type { WalletAction } from '../screens/shared/WalletScreen';

interface Props {
  action: WalletAction | null;
  balance: number;
  /** Pago Móvil del administrador (null si aún no lo configuró). */
  pagoMovil: PagoMovilDestination | null;
  /** Binance Pay de LITHIO para recargas (null si no está configurado). */
  binancePay?: BinancePayDestination | null;
  /** Método con el que se abre la recarga. */
  initialTopupMethod?: TopupMethod;
  /** Monto inicial para recargar (p. ej. el faltante de un viaje). */
  initialAmount?: number;
  onClose: () => void;
  /** Se llama tras una operación exitosa para recargar la billetera. */
  onDone: () => void;
}

const COPY: Record<WalletAction, { title: string; message: string; confirm: string }> = {
  recargar: {
    title: 'Recargar iones',
    message: 'Haz el Pago Móvil a estos datos, escribe la referencia y adjunta la captura. Los iones se acreditan cuando el administrador lo verifique.',
    confirm: 'Enviar recarga',
  },
  enviar: {
    title: 'Enviar a un enlace',
    message: 'Solo puedes enviar iones a tus enlaces. Máximo Li⁺ 50 por envío y Li⁺ 100 al día.',
    confirm: 'Enviar iones',
  },
  donar: {
    title: 'Donar al Fondo Solidario',
    message: 'Tu donación paga viajes a estudiantes que lo necesitan. Dona con tus iones o directo por Pago Móvil.',
    confirm: 'Donar',
  },
  retirar: {
    title: 'Retirar ganancias',
    message: 'Indica dónde recibir el pago. El monto queda retenido hasta que el administrador lo transfiera.',
    confirm: 'Solicitar retiro',
  },
  taller: {
    title: 'Mecánico de confianza',
    message: 'Paga servicios del taller aliado con tus iones. El administrador te confirma la cita.',
    confirm: '',
  },
};

/** Ícono de cada servicio del taller (el servidor guarda un nombre corto). */
const WORKSHOP_ICONS: Record<string, IconName> = {
  oil: 'droplet-outline',
  water: 'droplet-outline',
  'link-variant': 'link-2-outline',
  wrench: 'settings-2-outline',
  brake: 'stop-circle-outline',
  lightbulb: 'bulb-outline',
  tire: 'radio-button-off-outline',
  'spark-plug': 'flash-outline',
};

type DonationMethod = 'diamantes' | 'pago_movil';

const BINANCE_MESSAGE =
  'Envía el monto en USDT por Binance Pay a esta cuenta, escribe el ID de la orden y adjunta la captura. Los iones se acreditan cuando el administrador lo verifique.';

export const WalletActionSheet: React.FC<Props> = ({
  action,
  balance,
  pagoMovil,
  binancePay = null,
  initialTopupMethod,
  initialAmount,
  onClose,
  onDone,
}) => {
  const insets = useSafeAreaInsets();
  const [amount, setAmount] = useState('');
  const bcv = useBcvRate();
  const [text, setText] = useState('');
  const [note, setNote] = useState('');
  const [links, setLinks] = useState<LinkPerson[] | null>(null);
  const [recipient, setRecipient] = useState<string | null>(null);
  const [workshop, setWorkshop] = useState<WorkshopItem[] | null>(null);
  const [error, setError] = useState<string | undefined>();
  const [busy, setBusy] = useState(false);
  const [donationMethod, setDonationMethod] = useState<DonationMethod>('diamantes');
  const [donationMoreOpen, setDonationMoreOpen] = useState(false);
  const [receiptUri, setReceiptUri] = useState<string | null>(null);
  const [topupMethod, setTopupMethod] = useState<TopupMethod>('pago_movil');

  useEffect(() => {
    let cancelled = false;
    setAmount(action === 'recargar' && initialAmount && initialAmount > 0 ? initialAmount.toFixed(2) : '');
    setText('');
    setNote('');
    setRecipient(null);
    setError(undefined);
    setBusy(false);
    setDonationMethod('diamantes');
    setDonationMoreOpen(false);
    setReceiptUri(null);
    setTopupMethod(initialTopupMethod === 'binance_pay' && binancePay ? 'binance_pay' : 'pago_movil');
    if (action === 'enviar') {
      apiService
        .getLinks()
        .then((info) => {
          if (!cancelled) setLinks(info.links);
        })
        .catch(() => {
          if (!cancelled) setLinks([]);
        });
    }
    if (action === 'taller') {
      apiService
        .getWorkshop()
        .then((items) => {
          if (!cancelled) setWorkshop(items);
        })
        .catch(() => {
          if (!cancelled) setWorkshop([]);
        });
    }
    return () => {
      cancelled = true;
    };
    // Solo al abrir otra acción: no se reinicia el formulario mientras se escribe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [action]);

  if (!action) return null;
  const copy = COPY[action];
  // Recargas y donaciones por Pago Móvil: se paga al administrador y se adjunta la captura.
  const paysByPagoMovil = action === 'recargar' || (action === 'donar' && donationMethod === 'pago_movil');
  // Recarga por Binance Pay: mismo formulario, con los datos de Binance en vez del Pago Móvil.
  const byBinance = action === 'recargar' && topupMethod === 'binance_pay' && Boolean(binancePay);

  /** Sube la captura; si falla, el movimiento ya quedó y se adjunta luego desde la lista. */
  const sendReceipt = async (txId: number) => {
    if (!receiptUri) return true;
    try {
      await apiService.uploadWalletReceipt(txId, await photoFormValue(receiptUri, 'comprobante.jpg'));
      return true;
    } catch {
      return false;
    }
  };
  const receiptNote = (sent: boolean) =>
    sent ? '' : ' No se pudo subir la captura: adjúntala desde tus movimientos.';

  const finish = (title: string, message: string) => {
    onDone();
    onClose();
    Alert.alert(title, message);
  };

  const submit = async () => {
    if (busy) return;
    const value = Number(amount.replace(',', '.'));
    if (!(value > 0)) {
      setError('Escribe un monto mayor que cero.');
      return;
    }
    if (!paysByPagoMovil && value > balance) {
      setError(`Tu saldo es ${formatLi(balance)}.`);
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      if (action === 'recargar') {
        if (text.replace(/[\s-]/g, '').length < 4) throw new Error(byBinance ? 'Escribe el ID de la orden de Binance Pay.' : 'Escribe la referencia del Pago Móvil.');
        if (!receiptUri) throw new Error(byBinance ? 'Adjunta la captura del pago en Binance.' : 'Adjunta la captura del Pago Móvil.');
        const tx = await apiService.requestTopup(value, text.trim(), byBinance ? 'binance_pay' : 'pago_movil');
        const sent = await sendReceipt(tx.id);
        finish('Recarga enviada', `Verás los iones cuando el administrador confirme el pago.${receiptNote(sent)}`);
      } else if (action === 'enviar') {
        if (!recipient) throw new Error('Elige a qué enlace enviarle.');
        await apiService.sendDiamonds(recipient, value, note.trim());
        finish('Iones enviados', `Enviaste ${formatLi(value)}.`);
      } else if (action === 'donar' && donationMethod === 'pago_movil') {
        if (text.replace(/[\s-]/g, '').length < 4) throw new Error('Escribe la referencia del Pago Móvil.');
        if (!receiptUri) throw new Error('Adjunta la captura del Pago Móvil.');
        const tx = await apiService.donate(value, 'pago_movil', text.trim());
        const sent = await sendReceipt(tx.id);
        finish('¡Gracias por donar!', `Tu donación de ${formatLi(value)} se suma al fondo cuando el administrador la confirme.${receiptNote(sent)}`);
      } else if (action === 'donar') {
        await apiService.donate(value);
        finish('¡Gracias por donar!', `Aportaste ${formatLi(value)} al Fondo Solidario LITHIO.`);
      } else if (action === 'retirar') {
        if (text.trim().length < 6) throw new Error('Indica tu Pago Móvil o cuenta para recibir.');
        await apiService.requestWithdrawal(value, text.trim());
        finish('Retiro solicitado', 'El administrador te transferirá y lo verás como aprobado.');
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo completar.');
    } finally {
      setBusy(false);
    }
  };

  const redeem = (item: WorkshopItem) => {
    if (busy) return;
    Alert.alert(item.title, `Pagarás ${formatLi(item.cost)} del saldo. ¿Confirmas?`, [
      { text: 'Cancelar', style: 'cancel' },
      {
        text: 'Canjear',
        onPress: async () => {
          if (busy) return;
          setBusy(true);
          setError(undefined);
          try {
            await apiService.redeemWorkshop(item.id);
            finish('Canje enviado', 'El administrador te confirmará la cita en el taller.');
          } catch (e) {
            const msg = e instanceof Error ? e.message : 'Intenta de nuevo.';
            setError(msg);
            Alert.alert('No se pudo canjear', msg);
          } finally {
            setBusy(false);
          }
        },
      },
    ]);
  };

  return (
    <Modal visible transparent animationType="slide" onRequestClose={onClose} statusBarTranslucent>
      <KeyboardAvoidingView style={styles.flex} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
        <Pressable style={styles.scrim} onPress={onClose} accessibilityLabel="Cerrar" />
        <View style={[styles.sheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
          <View style={styles.handle} />
          <ScrollView showsVerticalScrollIndicator={false} keyboardShouldPersistTaps="handled" contentContainerStyle={styles.content}>
            <Text style={styles.title}>{copy.title}</Text>
            <Text style={styles.message}>{byBinance ? BINANCE_MESSAGE : copy.message}</Text>
            {action === 'donar' ? (
              <View style={styles.donationMethods} accessibilityRole="radiogroup">
                <Pressable
                  onPress={() => {
                    setDonationMethod('diamantes');
                    setError(undefined);
                  }}
                  style={[styles.chip, styles.chipCentered, donationMethod === 'diamantes' && styles.chipActive]}
                  accessibilityRole="radio"
                  accessibilityState={{ selected: donationMethod === 'diamantes' }}
                >
                  <Text style={[styles.chipText, donationMethod === 'diamantes' && styles.chipTextActive]}>
                    Con iones Li⁺
                  </Text>
                </Pressable>
                <Pressable
                  onPress={() => setDonationMoreOpen((open) => !open)}
                  style={[styles.chip, styles.chipCentered]}
                  accessibilityRole="button"
                  accessibilityState={{ expanded: donationMoreOpen }}
                >
                  <Text style={styles.chipText}>
                    Más métodos de pago {donationMoreOpen ? '▴' : '▾'}
                  </Text>
                </Pressable>
                {donationMoreOpen ? (
                  <Pressable
                    onPress={() => {
                      setDonationMethod('pago_movil');
                      setError(undefined);
                    }}
                    style={[styles.chip, styles.chipCentered, donationMethod === 'pago_movil' && styles.chipActive]}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: donationMethod === 'pago_movil' }}
                  >
                    <Text style={[styles.chipText, donationMethod === 'pago_movil' && styles.chipTextActive]}>
                      Por Pago Móvil
                    </Text>
                  </Pressable>
                ) : null}
              </View>
            ) : null}
            {action === 'recargar' && binancePay ? (
              <View style={styles.chips} accessibilityRole="radiogroup">
                {(['pago_movil', 'binance_pay'] as const).map((method) => {
                  const selected = topupMethod === method;
                  return (
                    <Pressable
                      key={method}
                      onPress={() => {
                        setTopupMethod(method);
                        setError(undefined);
                      }}
                      style={[styles.chip, styles.flex, styles.chipCentered, selected && styles.chipActive]}
                      accessibilityRole="radio"
                      accessibilityState={{ selected }}
                    >
                      <Text style={[styles.chipText, selected && styles.chipTextActive]}>
                        {method === 'pago_movil' ? 'Pago Móvil' : 'Binance Pay'}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            ) : null}
            {!paysByPagoMovil ? <Text style={styles.balance}>Disponible: {formatLi(balance)}</Text> : null}
            {paysByPagoMovil ? (
              byBinance && binancePay ? <BinancePayCard destination={binancePay} /> : <PagoMovilCard destination={pagoMovil} />
            ) : null}

            {action === 'taller' ? (
              workshop === null ? (
                <Text style={styles.message}>Cargando servicios…</Text>
              ) : (
                workshop.map((item) => {
                  const affordable = balance >= item.cost;
                  return (
                    <Pressable
                      key={item.id}
                      onPress={() => redeem(item)}
                      disabled={!affordable || busy}
                      style={({ pressed }) => [styles.option, (!affordable || busy) && styles.dim, pressed && styles.pressed]}
                      accessibilityRole="button"
                      accessibilityState={{ busy, disabled: !affordable || busy }}
                    >
                      <View style={styles.workshopIcon}>
                        <Icon name={WORKSHOP_ICONS[item.icon] ?? 'settings-2-outline'} size={22} color={theme.colors.secondary} />
                      </View>
                      <View style={styles.flex}>
                        <Text style={styles.optionTitle}>{item.title}</Text>
                        {item.description ? <Text style={styles.message}>{item.description}</Text> : null}
                        {!affordable ? <Text style={styles.missing}>Te faltan {formatLi(item.cost - balance)}</Text> : null}
                        {!affordable ? <ProgressTrack value={balance / item.cost} color={theme.colors.secondary} /> : null}
                      </View>
                      <Text style={styles.cost}>{formatLi(item.cost)}</Text>
                    </Pressable>
                  );
                })
              )
            ) : (
              <>
                {action === 'enviar' ? (
                  links === null ? (
                    <Text style={styles.message}>Cargando enlaces…</Text>
                  ) : links.length === 0 ? (
                    <Text style={styles.message}>Aún no tienes enlaces. Agrégalos desde Perfil → Enlaces con su código Li-XXXX.</Text>
                  ) : (
                    <View style={styles.chips}>
                      {links.map((person) => {
                        const selected = recipient === person.friend_code;
                        return (
                          <Pressable
                            key={person.user_id}
                            onPress={() => setRecipient(person.friend_code)}
                            style={[styles.chip, selected && styles.chipActive]}
                            accessibilityRole="radio"
                            accessibilityState={{ selected }}
                          >
                            <Text style={[styles.chipText, selected && styles.chipTextActive]}>{person.name}</Text>
                          </Pressable>
                        );
                      })}
                    </View>
                  )
                ) : null}

                <FormField
                  label="Monto en iones"
                  placeholder="0.00"
                  keyboardType="decimal-pad"
                  value={amount}
                  onChangeText={setAmount}
                  hint={
                    // Pago Móvil se paga en bolívares: se muestra cuánto transferir a tasa BCV.
                    paysByPagoMovil && !byBinance && bcv && Number(amount.replace(',', '.')) > 0
                      ? `Transfiere ${formatBs(Number(amount.replace(',', '.')), bcv)} · 1 Li⁺ = 1 USD a tasa BCV`
                      : '1 Li⁺ = 1 USD'
                  }
                />
                {paysByPagoMovil ? (
                  <>
                    <FormField
                      label={byBinance ? 'ID de la orden de Binance Pay' : 'Referencia del Pago Móvil'}
                      placeholder={byBinance ? 'Número de orden' : 'Últimos 6 dígitos'}
                      value={text}
                      onChangeText={setText}
                      maxLength={30}
                    />
                    <Pressable
                      onPress={async () => setReceiptUri((await pickDocumentPhoto()) ?? receiptUri)}
                      style={({ pressed }) => [styles.receiptPick, pressed && styles.pressed]}
                      accessibilityRole="button"
                    >
                      {receiptUri ? (
                        <Image source={{ uri: receiptUri }} style={styles.receiptThumb} accessibilityLabel="Captura elegida" />
                      ) : (
                        <Icon name="image-outline" size={22} color={theme.colors.diamond} />
                      )}
                      <Text style={styles.receiptPickText}>{receiptUri ? 'Cambiar captura del pago' : 'Adjuntar captura del pago'}</Text>
                    </Pressable>
                  </>
                ) : null}
                {action === 'retirar' ? (
                  <FormField
                    label="Dónde recibir"
                    placeholder="0414-1234567 · V-12345678 · Banco"
                    value={text}
                    onChangeText={setText}
                    maxLength={120}
                  />
                ) : null}
                {action === 'enviar' && links?.length ? (
                  <FormField label="Nota (opcional)" placeholder="Para el pasaje de mañana" value={note} onChangeText={setNote} maxLength={80} />
                ) : null}
                {error ? <Text style={styles.error}>{error}</Text> : null}
                <PrimaryButton
                  label={copy.confirm}
                  onPress={submit}
                  loading={busy}
                  disabled={(action === 'enviar' && !links?.length) || (paysByPagoMovil && !byBinance && !pagoMovil)}
                  accent={theme.colors.diamond}
                />
              </>
            )}
            {action === 'taller' && error ? <Text style={styles.error}>{error}</Text> : null}
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
};

/** Datos del Pago Móvil del administrador. Se pueden seleccionar y copiar. */
const PagoMovilCard: React.FC<{ destination: PagoMovilDestination | null }> = ({ destination }) =>
  destination ? (
    <View style={styles.pmCard} accessibilityLabel="Datos del Pago Móvil">
      <Text style={styles.pmTitle}>Pago Móvil de LITHIO</Text>
      <PmRow label="Teléfono" value={destination.phone} />
      {destination.bank ? <PmRow label="Banco" value={destination.bank} /> : null}
      {destination.id_number ? <PmRow label="Cédula" value={destination.id_number} /> : null}
      <PmRow label="Titular" value={destination.holder} />
      <Text style={styles.pmHint}>Mantén presionado un dato para copiarlo.</Text>
    </View>
  ) : (
    <Text style={styles.error}>El administrador aún no configuró su Pago Móvil. Intenta más tarde.</Text>
  );

/** Binance Pay de LITHIO para recargas. El dato se puede seleccionar y copiar. */
const BinancePayCard: React.FC<{ destination: BinancePayDestination }> = ({ destination }) => (
  <View style={styles.pmCard} accessibilityLabel="Datos de Binance Pay">
    <Text style={styles.pmTitle}>Binance Pay de LITHIO</Text>
    <PmRow label="Enviar a" value={destination.pay_id} />
    <PmRow label="Moneda" value="USDT · 1 Li⁺ = 1 USD" />
    <Text style={styles.pmHint}>Mantén presionado el dato para copiarlo. En Binance: Pay → Enviar.</Text>
    <Pressable
      onPress={() => void Linking.openURL(destination.url).catch(() => {})}
      style={({ pressed }) => [styles.receiptPick, pressed && styles.pressed]}
      accessibilityRole="button"
    >
      <Icon name="external-link-outline" size={22} color={theme.colors.diamond} />
      <Text style={styles.receiptPickText}>Abrir Binance</Text>
    </Pressable>
  </View>
);

const PmRow: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <View style={styles.pmRow}>
    <Text style={styles.pmLabel}>{label}</Text>
    <Text style={styles.pmValue} selectable>
      {value}
    </Text>
  </View>
);

const styles = themed(() => ({
  flex: {
    flex: 1,
  },
  chipCentered: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  pmCard: {
    gap: 8,
    padding: 14,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: theme.colors.diamond,
    backgroundColor: theme.colors.surface,
  },
  pmTitle: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.diamond,
  },
  pmRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 12,
  },
  pmLabel: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    color: theme.colors.textSecondary,
  },
  pmValue: {
    flexShrink: 1,
    textAlign: 'right',
    fontFamily: theme.fonts.monoBold,
    fontSize: 14,
    color: theme.colors.textPrimary,
  },
  pmHint: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    color: theme.colors.textMuted,
  },
  receiptPick: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 52,
    padding: 10,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderStyle: 'dashed',
    borderColor: theme.colors.diamond,
  },
  receiptThumb: {
    width: 40,
    height: 40,
    borderRadius: 8,
  },
  receiptPickText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.diamond,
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
    paddingHorizontal: 20,
    paddingTop: 10,
  },
  handle: {
    alignSelf: 'center',
    width: 40,
    height: 4,
    borderRadius: 2,
    backgroundColor: theme.colors.cardBorder,
    marginBottom: 12,
  },
  content: {
    gap: 14,
    paddingBottom: 8,
  },
  title: {
    fontFamily: theme.fonts.bold,
    fontSize: 20,
    color: theme.colors.textPrimary,
  },
  message: {
    fontFamily: theme.fonts.regular,
    fontSize: 13,
    lineHeight: 19,
    color: theme.colors.textSecondary,
  },
  balance: {
    fontFamily: theme.fonts.monoBold,
    fontSize: 14,
    color: theme.colors.diamond,
  },
  chips: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
  },
  donationMethods: {
    gap: 8,
  },
  chip: {
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.cardBorder,
  },
  chipActive: {
    backgroundColor: theme.colors.diamond,
    borderColor: theme.colors.diamond,
  },
  chipText: {
    fontFamily: theme.fonts.semibold,
    fontSize: 14,
    color: theme.colors.textPrimary,
  },
  chipTextActive: {
    color: theme.colors.bgDark,
  },
  option: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 14,
    borderRadius: theme.radius.lg,
    backgroundColor: theme.colors.surface,
    boxShadow: theme.glass.shadow,
    backgroundImage: theme.fx.sheen,
  },
  optionTitle: {
    fontFamily: theme.fonts.semibold,
    fontSize: 15,
    color: theme.colors.textPrimary,
  },
  workshopIcon: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.secondarySoft,
  },
  missing: {
    fontFamily: theme.fonts.semibold,
    fontSize: 12,
    color: theme.colors.gold,
    marginTop: 2,
  },
  cost: {
    fontFamily: theme.fonts.monoBold,
    fontSize: 14,
    color: theme.colors.diamond,
  },
  dim: {
    opacity: 0.45,
  },
  pressed: {
    opacity: 0.75,
  },
  error: {
    fontFamily: theme.fonts.medium,
    fontSize: 13,
    color: theme.colors.error,
  },
}));
