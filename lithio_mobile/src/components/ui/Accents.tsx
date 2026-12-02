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


import { View, Text, StyleProp, ViewStyle } from 'react-native';
import { theme, themed } from '../../constants/theme';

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
      <Text style={[styles.wmZ, { color: `${color}40`, fontSize: size * 0.13 }]}>{z}</Text>
      <Text style={[styles.wmSymbol, { color: `${color}24`, fontSize: size * 0.46, lineHeight: size * 0.52 }]}>{symbol}</Text>
      <Text style={[styles.wmMass, { color: `${color}40`, fontSize: size * 0.11 }]}>{mass}</Text>
    </View>
  );
}

/** Líneas visibles (nm) de los elementos de LITHIO, según el NIST Atomic Spectra Database. */
export const SPECTRA = {
  Li: [413.3, 460.3, 610.4, 670.8],
  Fe: [404.6, 427.2, 430.8, 438.4, 440.5, 495.8, 527.0, 532.8],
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

const styles = themed(() => ({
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
