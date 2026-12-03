/**
 * Accents.tsx — Detalles de fondo, con datos reales de química.
 *
 * Son decoración: van detrás del contenido, no se pueden tocar y los lectores
 * de pantalla los ignoran.
 *
 * - ElementWatermark: la casilla de un elemento en grande y muy tenue (número
 *   atómico, símbolo y masa atómica estándar de la IUPAC).
 * - SpectrumLines: las líneas de emisión visibles de un elemento sobre la franja
 *   de 380 a 750 nm. La del litio en 670,8 nm es el rojo carmesí del ensayo
 *   a la llama.
 */


import React from 'react';
import { View, Text, StyleProp, ViewStyle } from 'react-native';
import { theme, themed } from '../../constants/theme';
import { shells } from '../../utils/elements';
import { Icon, IconName } from './Icon';

const hidden = { pointerEvents: 'none' as const, accessibilityElementsHidden: true, importantForAccessibility: 'no-hide-descendants' as const };

interface WatermarkProps {
  symbol: string;
  z: number;
  /** Masa atómica estándar, ya con coma decimal («6,94»). */
  mass: string;
  color?: string;
  size?: number;
  style?: StyleProp<ViewStyle>;
}

export function ElementWatermark({ symbol, z, mass, color = theme.colors.primary, size = 120, style }: WatermarkProps) {
  return (
    <View {...hidden} style={[styles.watermark, { width: size, height: size, borderColor: `${color}1F` }, style]}>
      <Text allowFontScaling={false} style={[styles.wmZ, { color: `${color}40`, fontSize: size * 0.13 }]}>{z}</Text>
      <Text allowFontScaling={false} style={[styles.wmSymbol, { color: `${color}24`, fontSize: size * 0.46, lineHeight: size * 0.52 }]}>{symbol}</Text>
      <Text allowFontScaling={false} style={[styles.wmMass, { color: `${color}40`, fontSize: size * 0.11 }]}>{mass}</Text>
    </View>
  );
}

/** Líneas visibles del litio neutro (nm, NIST Handbook of Basic Atomic Spectroscopic Data). */
export const SPECTRA = {
  Li: [413.3, 460.3, 610.4, 670.8],
} as const;

/** Color aproximado de una longitud de onda visible (380–750 nm). */
function wavelengthColor(nm: number): string {
  const stops: [number, [number, number, number]][] = [
    [380, [97, 0, 97]], [440, [0, 0, 255]], [490, [0, 255, 255]], [510, [0, 255, 0]],
    [580, [255, 255, 0]], [645, [255, 0, 0]], [750, [128, 0, 0]],
  ];
  for (let i = 1; i < stops.length; i++) {
    const [b, cb] = stops[i];
    const [a, ca] = stops[i - 1];
    if (nm <= b) {
      const t = (nm - a) / (b - a);
      const c = ca.map((v, k) => Math.round(v + (cb[k] - v) * t));
      return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
    }
  }
  return 'rgb(128, 0, 0)';
}

export function SpectrumLines({ lines, height = 3, style }: { lines: readonly number[]; height?: number; style?: StyleProp<ViewStyle> }) {
  return (
    <View {...hidden} style={[styles.spectrum, { height }, style]}>
      {lines.map((nm) => (
        <View
          key={nm}
          style={[
            styles.line,
            { left: `${((nm - 380) / (750 - 380)) * 100}%`, backgroundColor: wavelengthColor(nm), boxShadow: `0 0 6px ${wavelengthColor(nm)}` },
          ]}
        />
      ))}
    </View>
  );
}

/**
 * ShellRings: modelo de capas de Bohr del elemento Z, con los electrones reales
 * por capa (Li 2·1, Fe 2·8·14·2, Kr 2·8·18·8). Dibujo tenue de fondo.
 */
export function ShellRings({ z, size = 160, color = theme.colors.primary, style }: { z: number; size?: number; color?: string; style?: StyleProp<ViewStyle> }) {
  const counts = shells(z);
  const c = size / 2;
  const dot = Math.max(4, size * 0.035);
  return (
    <View {...hidden} style={[{ position: 'absolute', width: size, height: size }, style]}>
      <View style={{ position: 'absolute', left: c - size * 0.05, top: c - size * 0.05, width: size * 0.1, height: size * 0.1, borderRadius: size, backgroundColor: `${color}40` }} />
      {counts.map((n, i) => {
        const r = (c - dot) * ((i + 1) / counts.length);
        return (
          <React.Fragment key={i}>
            <View style={{ position: 'absolute', left: c - r, top: c - r, width: r * 2, height: r * 2, borderRadius: r, borderWidth: 1, borderColor: `${color}2E` }} />
            {Array.from({ length: n }, (_, j) => {
              const a = (2 * Math.PI * j) / n - i * 0.9;
              return (
                <View key={j} style={{ position: 'absolute', left: c + r * Math.cos(a) - dot / 2, top: c + r * Math.sin(a) - dot / 2, width: dot, height: dot, borderRadius: dot, backgroundColor: `${color}66` }} />
              );
            })}
          </React.Fragment>
        );
      })}
    </View>
  );
}

/** Ícono de cada tema de la Reacción del día (los nombres vienen del backend). */
const TOPIC_ICON: Record<string, IconName> = {
  'Nanotecnología': 'cube-outline',
  'Inteligencia artificial': 'bulb-outline',
  'Ciberseguridad': 'shield-outline',
  'Oceanología': 'droplet-outline',
  'Ciencia de datos': 'bar-chart-outline',
  'Filosofía': 'book-open-outline',
  'UNC': 'award-outline',
  'Seguridad vial': 'car-outline',
  'Venezuela': 'map-outline',
  'Matemáticas': 'hash-outline',
  'Energía y ambiente': 'sun-outline',
  'Salud': 'heart-outline',
  'Arte y cultura': 'color-palette-outline',
  'Finanzas': 'trending-up-outline',
};

/** Dibujo grande y tenue del tema, inclinado, para el fondo de la pregunta. */
export function TopicGlyph({ topic, color = theme.colors.primary, size = 150, style }: { topic?: string | null; color?: string; size?: number; style?: StyleProp<ViewStyle> }) {
  const name: IconName = (topic && TOPIC_ICON[topic]) || 'atom';
  return (
    <View {...hidden} style={[styles.topicGlyph, style]}>
      <Icon name={name} size={size} color={`${color}14`} />
    </View>
  );
}

/** Enlace químico: dos átomos que comparten un par de electrones (enlace covalente). */
export function BondMotif({ color = theme.colors.primary, size = 180, style }: { color?: string; size?: number; style?: StyleProp<ViewStyle> }) {
  const atom = size * 0.42;
  const dot = Math.max(5, size * 0.035);
  return (
    <View {...hidden} style={[{ position: 'absolute', width: size, height: atom }, style]}>
      {[0, size - atom].map((left) => (
        <View key={left} style={{ position: 'absolute', left, top: 0, width: atom, height: atom, borderRadius: atom, borderWidth: 1.5, borderColor: `${color}2E` }} />
      ))}
      {[-dot * 0.9, dot * 0.9].map((dy) => (
        <View key={dy} style={{ position: 'absolute', left: size / 2 - dot / 2, top: atom / 2 - dot / 2 + dy, width: dot, height: dot, borderRadius: dot, backgroundColor: `${color}59` }} />
      ))}
    </View>
  );
}

const styles = themed(() => ({
  topicGlyph: {
    position: 'absolute',
    right: -24,
    top: 40,
    transform: [{ rotate: '-10deg' }],
  },
  watermark: {
    position: 'absolute',
    right: -14,
    top: -10,
    borderWidth: 2,
    borderRadius: 18,
    paddingHorizontal: 12,
    paddingVertical: 8,
    justifyContent: 'space-between',
    transform: [{ rotate: '8deg' }],
  },
  wmZ: {
    fontFamily: theme.fonts.semibold,
  },
  wmSymbol: {
    fontFamily: theme.fonts.bold,
    textAlign: 'center',
  },
  wmMass: {
    fontFamily: theme.fonts.semibold,
    textAlign: 'right',
    fontVariant: ['tabular-nums'],
  },
  spectrum: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: 'rgba(0, 0, 0, 0.18)',
  },
  line: {
    position: 'absolute',
    top: 0,
    bottom: 0,
    width: 2,
    marginLeft: -1,
    opacity: 0.85,
  },
}));
