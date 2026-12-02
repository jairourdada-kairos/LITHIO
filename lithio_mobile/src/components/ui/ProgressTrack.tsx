/**
 * ProgressTrack.tsx — Barra fina de «cuánto te falta» (Fe para un cupón, Li⁺ para el taller).
 *
 * El relleno es absoluto y sin hijos: animar su ancho no recalcula el resto del diseño.
 */

import React from 'react';
import { View } from 'react-native';
import Animated from 'react-native-reanimated';
import { theme, themed } from '../../constants/theme';

interface Props {
  /** Avance entre 0 y 1. */
  value: number;
  color?: string;
}

export const ProgressTrack: React.FC<Props> = ({ value, color = theme.colors.gold }) => {
  const pct = Math.max(0.04, Math.min(1, value)) * 100;
  return (
    <View style={styles.track} accessibilityRole="progressbar" accessibilityValue={{ min: 0, max: 100, now: Math.round(pct) }}>
      <Animated.View
        style={[
          styles.fill,
          { width: `${pct}%`, backgroundColor: color, transitionProperty: 'width', transitionDuration: 600, transitionTimingFunction: 'ease-out' },
        ]}
      />
    </View>
  );
};

const styles = themed(() => ({
  track: {
    height: 5,
    borderRadius: 3,
    overflow: 'hidden',
    backgroundColor: theme.colors.glassBorder,
    marginTop: 6,
    alignSelf: 'stretch',
  },
  fill: {
    position: 'absolute',
    left: 0,
    top: 0,
    bottom: 0,
    borderRadius: 3,
  },
}));
