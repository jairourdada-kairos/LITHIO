/**
 * DriverRequestScreen.tsx — «Quiero ser conductor», sin crear otra cuenta
 *
 * Etapa 1 (solicitud): unas preguntas cortas. El administrador la revisa.
 * Etapa 2 (formulario): cuando la habilita, se piden los datos de la moto,
 * tres fotos (frente, lado y placa), los datos de cobro y una cita tentativa
 * para la revisión mecánica. Después se sigue el estado hasta la aprobación
 * (alrededor de una semana).
 */

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { View, Text, ScrollView, RefreshControl, Pressable, Switch, Image, Alert } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { theme, themed } from '../../constants/theme';
import { ScreenHeader } from '../../components/ui/ScreenHeader';
import { FormField } from '../../components/FormField';
import { PrimaryButton } from '../../components/brand/PrimaryButton';
import { PressableScale } from '../../components/brand/PressableScale';
import { Icon, IconName } from '../../components/ui/Icon';
import { apiService, DriverApplication, MotoPhotoSlot } from '../../services/api';
import { photoFormValue, pickDocumentPhoto } from '../../services/avatar';
import { wsService } from '../../services/websocket';
import type { AuthUser } from '../../services/auth';

interface Props {
  user: AuthUser;
  onBack: () => void;
}

const PHOTO_SLOTS: { key: MotoPhotoSlot; label: string }[] = [
  { key: 'frente', label: 'Frente' },
  { key: 'lado', label: 'Lado' },
  { key: 'placa', label: 'Placa' },
];

const STAGES: { key: string; label: string; icon: IconName }[] = [
  { key: 'solicitud', label: 'Solicitud', icon: 'paper-plane-outline' },
  { key: 'formulario', label: 'Formulario', icon: 'file-text-outline' },
  { key: 'revision', label: 'Revisión', icon: 'search-outline' },
  { key: 'aprobado', label: 'Aprobado', icon: 'checkmark-circle-outline' },
];

const STAGE_OF: Record<string, number> = {
  solicitud: 0,
  formulario: 1,
  pendiente: 2,
  en_revision: 2,
  inspeccion: 2,
  aprobado: 3,
};

const TIMES = ['8:00 a. m.', '10:00 a. m.', '1:00 p. m.', '3:00 p. m.'];

/** Próximos 6 días hábiles (lunes a sábado) para proponer la revisión. */
function nextDays(): string[] {
  const days: string[] = [];
  const date = new Date();
  while (days.length < 6) {
    date.setDate(date.getDate() + 1);
    if (date.getDay() === 0) continue;
    const label = date.toLocaleDateString('es-VE', { weekday: 'long', day: 'numeric', month: 'short' });
    days.push(label.charAt(0).toUpperCase() + label.slice(1));
  }
  return days;
}

export const DriverRequestScreen: React.FC<Props> = ({ user, onBack }) => {
  const insets = useSafeAreaInsets();
  const accent = theme.colors.secondary;
  const [application, setApplication] = useState<DriverApplication | null | undefined>(undefined);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);

  // Etapa 1
  const [ownMoto, setOwnMoto] = useState(true);
  const [license, setLicense] = useState(true);
  const [moto, setMoto] = useState('');
  const [note, setNote] = useState('');

  // Etapa 2
  const [color, setColor] = useState('');
  const [plate, setPlate] = useState('');
  const [year, setYear] = useState('');
  const [licenseNumber, setLicenseNumber] = useState('');
  const [helmet, setHelmet] = useState(true);
  const [pmPhone, setPmPhone] = useState('');
  const [pmBank, setPmBank] = useState('');
  const [pmId, setPmId] = useState('');
  const [binance, setBinance] = useState('');
  const [day, setDay] = useState<string | null>(null);
  const [time, setTime] = useState<string | null>(null);
  const [uploading, setUploading] = useState<MotoPhotoSlot | null>(null);
  const [previews, setPreviews] = useState<Partial<Record<MotoPhotoSlot, string>>>({});
  const days = useMemo(nextDays, []);

  const load = useCallback(async () => {
    setRefreshing(true);
    try {
      const data = await apiService.getDriverApplication();
      setApplication(data);
      if (data.moto?.brand_model) setMoto((current) => current || data.moto.brand_model);
    } catch {
      // 404: todavía no hay postulación.
      setApplication(null);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // El administrador cambia el estado: se refleja al instante.
  useEffect(
    () =>
      wsService.subscribe((msg) => {
        if (msg.type === 'DRIVER_APPLICATION_UPDATED' && msg.application) setApplication(msg.application);
      }),
    []
  );

  const sendRequest = async () => {
    if (moto.trim().length < 2) {
      Alert.alert('Falta tu moto', 'Escribe la marca y el modelo de tu moto.');
      return;
    }
    setBusy(true);
    try {
      setApplication(
        await apiService.applyToDrive({ has_own_moto: ownMoto, has_license: license, moto_brand_model: moto.trim(), note: note.trim() || undefined })
      );
    } catch (error) {
      Alert.alert('No se pudo enviar', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setBusy(false);
    }
  };

  const addPhoto = async (slot: MotoPhotoSlot) => {
    const uri = await pickDocumentPhoto();
    if (!uri) return;
    setUploading(slot);
    try {
      const updated = await apiService.uploadMotoPhoto(slot, await photoFormValue(uri, `${slot}.jpg`));
      setPreviews((current) => ({ ...current, [slot]: uri }));
      setApplication(updated);
    } catch (error) {
      Alert.alert('No se pudo subir la foto', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setUploading(null);
    }
  };

  const sendForm = async () => {
    if (!day || !time) {
      Alert.alert('Falta tu cita', 'Elige un día y una hora tentativos para revisar tu moto.');
      return;
    }
    setBusy(true);
    try {
      setApplication(
        await apiService.submitDriverForm({
          moto_brand_model: moto.trim(),
          moto_color: color.trim(),
          plate: plate.trim(),
          moto_year: year ? Number(year) : undefined,
          license_number: licenseNumber.trim(),
          helmet_provided: helmet,
          mobile_payment_number: pmPhone.trim() || undefined,
          mobile_payment_bank: pmBank.trim() || undefined,
          mobile_payment_id: pmId.trim() || undefined,
          binance_address: binance.trim() || undefined,
          inspection_proposed: `${day} · ${time}`,
        })
      );
    } catch (error) {
      Alert.alert('Revisa tus datos', error instanceof Error ? error.message : 'Intenta de nuevo.');
    } finally {
      setBusy(false);
    }
  };

  const status = application?.status;
  const stage = status ? STAGE_OF[status] ?? -1 : -1;
  const photos = application?.photos ?? [];
  const showRequestForm = application === null || status === 'rechazado';

  return (
    <View style={styles.root}>
      <ScreenHeader title="Quiero ser conductor" onBack={onBack} />
      <ScrollView
        showsVerticalScrollIndicator={false}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.scroll, { paddingBottom: insets.bottom + 32 }]}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={load} tintColor={accent} />}
      >
        {/* Etapas: siempre visibles para saber qué falta */}
        <View style={[styles.card, styles.stages]}>
          {STAGES.map((item, index) => {
            const done = stage > index || status === 'aprobado';
            const active = stage === index;
            return (
              <View key={item.key} style={styles.stage}>
                <View style={[styles.stageDot, (done || active) && { backgroundColor: accent, borderColor: accent }]}>
                  <Icon name={done ? 'checkmark-outline' : item.icon} size={16} color={done || active ? theme.colors.bgDark : theme.colors.textMuted} />
                </View>
                <Text style={[styles.stageLabel, (done || active) && { color: theme.colors.textPrimary }]}>{item.label}</Text>
              </View>
            );
          })}
        </View>

        {application === undefined ? null : showRequestForm ? (
          <View style={styles.card}>
            <Text style={styles.title}>Maneja con LITHIO</Text>
            <Text style={styles.body}>
              Usa tu misma cuenta. Primero cuéntanos de tu moto; si todo va bien, te habilitamos el formulario completo.
            </Text>
            {status === 'rechazado' && application?.notes ? <Text style={styles.warning}>Nota del equipo: {application.notes}</Text> : null}
            <ToggleRow label="Tengo moto propia" value={ownMoto} onChange={setOwnMoto} />
            <ToggleRow label="Tengo licencia vigente" value={license} onChange={setLicense} />
            <FormField label="Marca y modelo de la moto" value={moto} onChangeText={setMoto} placeholder="Ej.: Bera SBR 150" required accent={accent} />
            <FormField label="¿Algo más que debamos saber?" value={note} onChangeText={setNote} placeholder="Opcional" maxLength={300} accent={accent} />
            <PrimaryButton label="Enviar solicitud" onPress={() => void sendRequest()} loading={busy} accent={accent} />
          </View>
        ) : status === 'solicitud' ? (
          <StatusCard icon="paper-plane-outline" title="Solicitud enviada" body={application?.message ?? ''} />
        ) : status === 'formulario' ? (
          <View style={styles.card}>
            <Text style={styles.title}>Completa tu formulario</Text>
            <Text style={styles.body}>{application?.message}</Text>

            <Text style={styles.section}>Tu moto</Text>
            <FormField label="Marca y modelo" value={moto} onChangeText={setMoto} required accent={accent} />
            <View style={styles.row}>
              <FormField label="Color" value={color} onChangeText={setColor} required accent={accent} containerStyle={styles.flex} />
              <FormField label="Año" value={year} onChangeText={setYear} keyboardType="number-pad" maxLength={4} accent={accent} containerStyle={styles.flex} />
            </View>
            <FormField label="Placa" value={plate} onChangeText={setPlate} autoCapitalize="characters" required accent={accent} />
            <FormField label="Número de licencia" value={licenseNumber} onChangeText={setLicenseNumber} required accent={accent} />
            <ToggleRow label="Llevo casco para el pasajero" value={helmet} onChange={setHelmet} />

            <Text style={styles.section}>Fotos de la moto</Text>
            <View style={styles.photos}>
              {PHOTO_SLOTS.map((slot) => {
                const ready = photos.includes(slot.key);
                return (
                  <PressableScale
                    key={slot.key}
                    variant="glass"
                    style={[styles.photo, ready && { borderColor: accent }]}
                    onPress={() => void addPhoto(slot.key)}
                    accessibilityLabel={`Foto de la moto: ${slot.label}`}
                  >
                    {previews[slot.key] ? <Image source={{ uri: previews[slot.key] }} style={styles.photoImage} /> : null}
                    <View style={styles.photoLabel}>
                      <Icon name={ready ? 'checkmark-circle-outline' : uploading === slot.key ? 'loader-outline' : 'camera-outline'} size={20} color={ready ? accent : theme.colors.textSecondary} />
                      <Text style={styles.photoText}>{slot.label}</Text>
                    </View>
                  </PressableScale>
                );
              })}
            </View>

            <Text style={styles.section}>Dónde te pagamos</Text>
            <FormField label="Pago Móvil: teléfono" value={pmPhone} onChangeText={setPmPhone} keyboardType="phone-pad" accent={accent} />
            <View style={styles.row}>
              <FormField label="Banco" value={pmBank} onChangeText={setPmBank} accent={accent} containerStyle={styles.flex} />
              <FormField label="Cédula" value={pmId} onChangeText={setPmId} accent={accent} containerStyle={styles.flex} />
            </View>
            <FormField label="Binance Pay (opcional)" value={binance} onChangeText={setBinance} autoCapitalize="none" accent={accent} />

            <Text style={styles.section}>Cita tentativa de revisión mecánica</Text>
            <View style={styles.chips}>
              {days.map((option) => (
                <Chip key={option} label={option} selected={day === option} onPress={() => setDay(option)} />
              ))}
            </View>
            <View style={styles.chips}>
              {TIMES.map((option) => (
                <Chip key={option} label={option} selected={time === option} onPress={() => setTime(option)} />
              ))}
            </View>
            <Text style={styles.hint}>Es tentativa: el equipo de LITHIO te confirma la fecha y el lugar.</Text>

            <PrimaryButton label="Enviar formulario" onPress={() => void sendForm()} loading={busy} accent={accent} />
          </View>
        ) : status === 'aprobado' ? (
          <StatusCard icon="checkmark-circle-outline" title="¡Ya eres conductor!" body="Vuelve a abrir LITHIO y entra en modo conductor desde Cuenta." />
        ) : (
          <StatusCard
            icon="search-outline"
            title="Estamos revisando tu postulación"
            body={`${application?.message ?? ''} La aprobación tarda alrededor de una semana.`}
            extra={
              application?.inspection_date
                ? `Cita confirmada: ${application.inspection_date}`
                : application?.inspection_proposed
                  ? `Cita propuesta: ${application.inspection_proposed}`
                  : undefined
            }
          />
        )}
        <Text style={styles.footer}>Cuenta: {user.email}</Text>
      </ScrollView>
    </View>
  );
};

const ToggleRow: React.FC<{ label: string; value: boolean; onChange: (value: boolean) => void }> = ({ label, value, onChange }) => (
  <View style={styles.toggle}>
    <Text style={styles.toggleText}>{label}</Text>
    <Switch value={value} onValueChange={onChange} trackColor={{ true: theme.colors.secondary }} />
  </View>
);

const Chip: React.FC<{ label: string; selected: boolean; onPress: () => void }> = ({ label, selected, onPress }) => (
  <Pressable
    onPress={onPress}
    style={[styles.chip, selected && { backgroundColor: theme.colors.secondarySoft, borderColor: theme.colors.secondary }]}
    accessibilityRole="button"
    accessibilityState={{ selected }}
  >
    <Text style={[styles.chipText, selected && { color: theme.colors.textPrimary }]}>{label}</Text>
  </Pressable>
);

const StatusCard: React.FC<{ icon: IconName; title: string; body: string; extra?: string }> = ({ icon, title, body, extra }) => (
  <View style={[styles.card, styles.center]}>
    <View style={styles.statusIcon}>
      <Icon name={icon} size={32} color={theme.colors.secondary} />
    </View>
    <Text style={[styles.title, styles.centerText]}>{title}</Text>
    <Text style={[styles.body, styles.centerText]}>{body}</Text>
    {extra ? <Text style={[styles.extra, styles.centerText]}>{extra}</Text> : null}
  </View>
);

const styles = themed(() => ({
  root: { flex: 1, backgroundColor: theme.colors.bgDark },
  scroll: { paddingHorizontal: 20, gap: 16 },
  card: {
    backgroundColor: theme.colors.surface,
    borderColor: theme.colors.cardBorder,
    borderWidth: 1,
    borderRadius: theme.radius.lg,
    padding: 18,
    gap: 12,
    boxShadow: theme.fx.cardGlow(theme.colors.secondary),
  },
  stages: { flexDirection: 'row' as const, justifyContent: 'space-between' as const },
  stage: { flex: 1, alignItems: 'center' as const, gap: 6 },
  stageDot: {
    width: 34,
    height: 34,
    borderRadius: 17,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    alignItems: 'center' as const,
    justifyContent: 'center' as const,
  },
  stageLabel: { fontFamily: theme.fonts.medium, fontSize: 12, color: theme.colors.textMuted },
  title: { fontFamily: theme.fonts.bold, fontSize: 20, color: theme.colors.textPrimary },
  body: { fontFamily: theme.fonts.regular, fontSize: 14, lineHeight: 20, color: theme.colors.textSecondary },
  warning: { fontFamily: theme.fonts.medium, fontSize: 13, color: theme.colors.error },
  section: { fontFamily: theme.fonts.semibold, fontSize: 13, letterSpacing: 1, color: theme.colors.secondary, marginTop: 6, textTransform: 'uppercase' as const },
  row: { flexDirection: 'row' as const, gap: 12 },
  flex: { flex: 1 },
  toggle: { flexDirection: 'row' as const, alignItems: 'center' as const, justifyContent: 'space-between' as const, minHeight: 44 },
  toggleText: { fontFamily: theme.fonts.medium, fontSize: 15, color: theme.colors.textPrimary },
  photos: { flexDirection: 'row' as const, gap: 10 },
  photo: {
    flex: 1,
    aspectRatio: 1,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
    overflow: 'hidden' as const,
    alignItems: 'center' as const,
    justifyContent: 'center' as const,
  },
  photoImage: { position: 'absolute' as const, width: '100%' as const, height: '100%' as const, opacity: 0.55 },
  photoLabel: { alignItems: 'center' as const, gap: 4 },
  photoText: { fontFamily: theme.fonts.semibold, fontSize: 13, color: theme.colors.textPrimary },
  chips: { flexDirection: 'row' as const, flexWrap: 'wrap' as const, gap: 8 },
  chip: {
    paddingHorizontal: 12,
    minHeight: 36,
    justifyContent: 'center' as const,
    borderRadius: theme.radius.full,
    borderWidth: 1,
    borderColor: theme.colors.glassBorder,
  },
  chipText: { fontFamily: theme.fonts.medium, fontSize: 13, color: theme.colors.textSecondary },
  hint: { fontFamily: theme.fonts.regular, fontSize: 12, color: theme.colors.textMuted },
  center: { alignItems: 'center' as const },
  centerText: { textAlign: 'center' as const },
  statusIcon: {
    width: 64,
    height: 64,
    borderRadius: 32,
    alignItems: 'center' as const,
    justifyContent: 'center' as const,
    backgroundColor: theme.colors.secondarySoft,
  },
  extra: { fontFamily: theme.fonts.semibold, fontSize: 14, color: theme.colors.secondary },
  footer: { fontFamily: theme.fonts.regular, fontSize: 12, color: theme.colors.textMuted, textAlign: 'center' as const },
}));
