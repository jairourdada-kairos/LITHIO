/**
 * ResponsiveFrame.tsx — La app se ve como un teléfono en cualquier pantalla
 *
 * En teléfonos no hace nada. En tabletas, monitores y televisores la interfaz
 * se centra en una columna del ancho de un teléfono (sin estirar tarjetas ni
 * botones). En la web, si la pantalla es grande (monitor, televisor), además
 * se agranda todo en proporción para que letras y botones se lean de lejos.
 *
 * useFrameDimensions() da el tamaño de esa columna; úsalo en lugar de
 * useWindowDimensions() para calcular tamaños.
 */

import React, { createContext, useContext, useMemo } from 'react';
import { Platform, useWindowDimensions, View } from 'react-native';
import { theme, themed } from '../constants/theme';

/** Ancho de la columna en pantallas anchas (unidades de la app, antes de agrandar). */
const FRAME_MAX_WIDTH = 520;
/** Por debajo de este ancho la pantalla se usa entera (teléfonos). */
const PHONE_MAX_WIDTH = 600;
/** Alto de referencia: a partir de aquí la web agranda la interfaz. */
const BASE_HEIGHT = 820;
const MAX_SCALE = 2.4;

type FrameSize = { width: number; height: number };
const FrameContext = createContext<FrameSize | null>(null);

export function useFrameDimensions(): FrameSize {
  const win = useWindowDimensions();
  return useContext(FrameContext) ?? { width: win.width, height: win.height };
}

export const ResponsiveFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { width, height } = useWindowDimensions();
  const wide = width > PHONE_MAX_WIDTH;
  // Solo la web agranda (monitores y televisores); en tabletas nativas no hace falta.
  const scale = wide && Platform.OS === 'web' && height > BASE_HEIGHT && width >= 1000
    ? Math.min(height / BASE_HEIGHT, MAX_SCALE)
    : 1;
  const frame = useMemo<FrameSize>(
    () => (wide ? { width: Math.min(FRAME_MAX_WIDTH, width / scale), height: height / scale } : { width, height }),
    [wide, width, height, scale],
  );

  // En teléfonos se recorta lo que sobresale (brillos decorativos), para que el
  // navegador del teléfono no ensanche la página ni permita moverla de lado.
  if (!wide) {
    return (
      <FrameContext.Provider value={frame}>
        <View style={styles.phone}>{children}</View>
      </FrameContext.Provider>
    );
  }

  return (
    <FrameContext.Provider value={frame}>
      <View style={styles.backdrop}>
        <View
          style={[
            styles.column,
            { width: frame.width, height: frame.height },
            // `zoom` agranda letras, botones y toques por igual (solo web).
            scale !== 1 ? ({ zoom: scale } as object) : null,
          ]}
        >
          {children}
        </View>
      </View>
    </FrameContext.Provider>
  );
};

const styles = themed(() => ({
  phone: {
    flex: 1,
    overflow: 'hidden',
  },
  backdrop: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colors.bgDark,
  },
  column: {
    overflow: 'hidden',
    backgroundColor: theme.colors.bgDark,
    borderLeftWidth: 1,
    borderRightWidth: 1,
    borderColor: `${theme.colors.secondary}33`,
  },
}));
