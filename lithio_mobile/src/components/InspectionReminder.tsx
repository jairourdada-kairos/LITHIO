/**
 * InspectionReminder.tsx — Recordatorio de la cita de inspección en el inicio
 *
 * Cuando el administrador cita al futuro conductor (estado «inspeccion»), su
 * inicio de pasajero muestra la fecha y el lugar, y qué llevar. Se actualiza
 * al instante por WebSocket. Tocarlo abre su postulación.
 */

import React, { useEffect, useState } from 'react';
import { View, Text } from 'react-native';
import Animated, { FadeIn, ReduceMotion } from 'react-native-reanimated';
import { theme, themed } from '../constants/theme';
import { Icon } from './ui/Icon';
import { PressableScale } from './brand/PressableScale';
import { apiService, DriverApplication } from '../services/api';
import { wsService } from '../services/websocket';

export const InspectionReminder: React.FC<{ onPress: () => void }> = ({ onPress }) => {
  const [application, setApplication] = useState<DriverApplication | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiService
      .getDriverApplication()
      .then((data) => !cancelled && setApplication(data))
      .catch(() => {}); // 404: no se ha postulado.
    const unsubscribe = wsService.subscribe((msg) => {
      if (msg.type === 'DRIVER_APPLICATION_UPDATED' && msg.application) setApplication(msg.application as DriverApplication);
    });
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  if (application?.status !== 'inspeccion') return null;

  return (
    <Animated.View entering={FadeIn.duration(220).reduceMotion(ReduceMotion.System)}>
      <PressableScale variant="glass" style={styles.card} onPress={onPress} accessibilityLabel="Ver mi cita de inspección de conductor">
        <View style={styles.badge}>
          <Icon name="calendar-outline" size={22} color={theme.colors.secondary} />
        </View>
        <View style={styles.flex}>
          <Text style={styles.kicker}>Tu cita para ser conductor</Text>
          <Text style={styles.date}>{application.inspection_date || 'Te contactaremos para la fecha'}</Text>
          <Text style={styles.hint}>Lleva tu cédula, licencia, carnet de circulación y la moto.</Text>
        </View>
        <Icon name="chevron-right-outline" size={22} color={theme.colors.secondary} />
      </PressableScale>
    </Animated.View>
  );
};

const styles = themed(() => ({
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    padding: 14,
    borderRadius: theme.radius.lg,
    borderWidth: 1,
    borderColor: `${theme.colors.secondary}55`,
  },
  badge: {
    width: 44,
    height: 44,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: `${theme.colors.secondary}1F`,
  },
  flex: {
    flex: 1,
  },
  kicker: {
    fontFamily: theme.fonts.medium,
    fontSize: 12,
    color: theme.colors.secondary,
  },
  date: {
    fontFamily: theme.fonts.bold,
    fontSize: 16,
    color: theme.colors.textPrimary,
    marginTop: 2,
  },
  hint: {
    fontFamily: theme.fonts.regular,
    fontSize: 12,
    lineHeight: 16,
    color: theme.colors.textSecondary,
    marginTop: 4,
  },
}));
