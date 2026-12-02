/**
 * elements.ts — Nivel por elemento químico
 *
 * El backend calcula el elemento según el Fe histórico; aquí se arma la
 * configuración electrónica (p. ej. Litio = 1s² 2s¹) para mostrarla.
 */

export interface Level {
  z: number;
  symbol: string;
  name: string;
  fe_lifetime: number;
  current_threshold: number;
  next_threshold: number | null;
  next_symbol: string | null;
  next_name: string | null;
  perk?: string | null;
  next_perk?: { z: number; symbol: string; name: string; perk: string; threshold: number } | null;
}

export interface LevelElement {
  z: number;
  symbol: string;
  name: string;
  threshold: number;
  perk: string | null;
  unlocked: boolean;
  current: boolean;
}

// Orden de llenado de orbitales (regla de Madelung) y su capacidad.
const ORBITALS: [string, number][] = [
  ['1s', 2], ['2s', 2], ['2p', 6], ['3s', 2], ['3p', 6], ['4s', 2], ['3d', 10], ['4p', 6],
];
const SUPERSCRIPT = '⁰¹²³⁴⁵⁶⁷⁸⁹';
const toSuperscript = (n: number) => String(n).split('').map((d) => SUPERSCRIPT[Number(d)]).join('');

// Excepciones reales a la regla de Madelung dentro de H–Kr: el cromo y el cobre
// pasan un electrón de 4s a 3d (capa d a medio llenar o llena es más estable).
const EXCEPTIONS: Record<number, Record<string, number>> = {
  24: { '4s': 1, '3d': 5 },
  29: { '4s': 1, '3d': 10 },
};

/** Electrones por orbital, en orden de llenado: Fe → 1s² 2s² 2p⁶ 3s² 3p⁶ 4s² 3d⁶. */
function orbitalFilling(z: number): [string, number][] {
  let remaining = z;
  const parts: [string, number][] = [];
  for (const [orbital, capacity] of ORBITALS) {
    if (remaining <= 0) break;
    const electrons = Math.min(capacity, remaining);
    parts.push([orbital, electrons]);
    remaining -= electrons;
  }
  const fix = EXCEPTIONS[z];
  return fix ? parts.map(([orbital, n]) => [orbital, fix[orbital] ?? n]) : parts;
}

export function electronConfiguration(z: number): string {
  return orbitalFilling(z)
    .map(([orbital, n]) => `${orbital}${toSuperscript(n)}`)
    .join(' ');
}

/**
 * Electrones por capa (n = 1, 2, 3, 4), sumando los orbitales de cada capa.
 * Así el hierro da 2, 8, 14, 2 (sus 3d están en la capa 3), no 2, 8, 8, 8.
 */
export function shells(z: number): number[] {
  const byShell = [0, 0, 0, 0];
  for (const [orbital, n] of orbitalFilling(z)) byShell[Number(orbital[0]) - 1] += n;
  return byShell.filter((n) => n > 0);
}

/** Progreso de 0 a 1 hacia el siguiente elemento. */
export function levelProgress(level: Level): number {
  if (!level.next_threshold) return 1;
  const span = level.next_threshold - level.current_threshold;
  return Math.min(1, Math.max(0, (level.fe_lifetime - level.current_threshold) / span));
}

export const FALLBACK_LEVEL: Level = {
  z: 1,
  symbol: 'H',
  name: 'Hidrógeno',
  fe_lifetime: 0,
  current_threshold: 0,
  next_threshold: 50,
  next_symbol: 'He',
  next_name: 'Helio',
};
