/**
 * session.ts — Sesión con modo automático
 *
 * Se entra con una sola puerta (como Instagram) y el modo sale de la cuenta:
 * un conductor aprobado entra como conductor; cualquier otra cuenta, como
 * pasajero. Quien tiene los dos modos puede cambiar dentro de la app.
 * El modo y el perfil se recuerdan: sin red, la sesión sigue abierta.
 */

import { EmailVerificationPending } from './emailGate';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Platform } from 'react-native';
import { onAuthStateChanged, signOut as firebaseSignOut, User as FirebaseUser } from '@firebase/auth';
import { getFirebaseAuth, authenticatedFetch } from './firebase';
import { wsService } from './websocket';
import { loadDeviceSession, setDeviceSession } from './deviceSession';
import type { AuthUser } from './auth';
import { API_BASE } from '../config/api';

export type SessionRole = 'pasajero' | 'conductor';

const ROLE_KEY = 'lithio.sessionRole';
const USER_KEY = 'lithio.sessionUser';

/** Conductor con la postulación aprobada: puede usar el modo conductor. */
export function canDrive(user: AuthUser): boolean {
  return (user.role === 'conductor' || user.role === 'ambos') && (user.driver_status ?? 'aprobado') === 'aprobado';
}

/** Modo con el que entra la cuenta: conductor si está aprobado; si no, pasajero. */
export function defaultRole(user: AuthUser): SessionRole {
  return canDrive(user) ? 'conductor' : 'pasajero';
}

async function rememberUser(user: AuthUser): Promise<void> {
  try {
    await AsyncStorage.setItem(USER_KEY, JSON.stringify(user));
  } catch {
    // Sin almacenamiento: al reabrir sin red habrá que entrar de nuevo.
  }
}

/** Devuelve un mensaje si la cuenta no puede usar ese rol, o null si puede. */
export function roleAccessError(user: AuthUser, role: SessionRole): string | null {
  if (role === 'conductor' && !canDrive(user)) {
    return 'Tu cuenta todavía no tiene el modo conductor. Postúlate desde Cuenta → Quiero ser conductor.';
  }
  return null;
}

export async function saveSessionRole(role: SessionRole, user?: AuthUser): Promise<void> {
  if (user) await rememberUser(user);
  try {
    await AsyncStorage.setItem(ROLE_KEY, role);
  } catch {
    // Sin almacenamiento la sesión funciona igual; solo no se restaura al reabrir.
  }
}

/** Toma la cuenta para este dispositivo: cualquier otro queda desconectado. */
export async function claimDeviceSession(): Promise<void> {
  // La web tiene su propia ranura de sesión: abrirla o recargarla no cierra el teléfono.
  const platform = Platform.OS === 'web' ? '?platform=web' : '';
  const response = await authenticatedFetch(`${API_BASE}/api/sessions${platform}`, { method: 'POST' });
  if (response.status === 428) throw new EmailVerificationPending();
  if (!response.ok) throw new Error('No se pudo iniciar la sesión en este dispositivo. Intenta de nuevo.');
  const body = await response.json();
  await setDeviceSession(body.session_id);
}

export async function signOut(): Promise<void> {
  wsService.disconnect();
  await setDeviceSession(null);
  try {
    await AsyncStorage.multiRemove([ROLE_KEY, USER_KEY]);
  } catch {
    // Nada que limpiar.
  }
  try {
    await firebaseSignOut(getFirebaseAuth());
  } catch {
    // Firebase sin configurar: no había sesión que cerrar.
  }
}

function firstAuthState(): Promise<FirebaseUser | null> {
  return new Promise((resolve) => {
    const unsubscribe = onAuthStateChanged(getFirebaseAuth(), (user) => {
      unsubscribe();
      resolve(user);
    });
  });
}

/** Recupera la sesión anterior. Sin red usa el perfil guardado: la sesión del pasajero sigue abierta. */
export async function restoreSession(): Promise<{ user: AuthUser; role: SessionRole } | null> {
  try {
    const firebaseUser = await firstAuthState();
    if (!firebaseUser) return null;
    // Sin sesión de dispositivo guardada (o reemplazada): hay que entrar de nuevo.
    if (!(await loadDeviceSession())) return null;
    const saved = (await AsyncStorage.getItem(ROLE_KEY)) as SessionRole | null;
    let user: AuthUser | null = null;
    try {
      const response = await authenticatedFetch(`${API_BASE}/api/users/me`);
      // 401/403: la cuenta ya no es válida. Otros errores: se usa el perfil guardado.
      if (response.status === 401 || response.status === 403) return null;
      if (response.ok) user = await response.json();
    } catch {
      // Sin red: se sigue con el perfil guardado.
    }
    if (!user) {
      const cached = await AsyncStorage.getItem(USER_KEY);
      user = cached ? (JSON.parse(cached) as AuthUser) : null;
    }
    if (!user) return null;
    await rememberUser(user);
    const role = saved && !roleAccessError(user, saved) ? saved : defaultRole(user);
    return { user, role };
  } catch {
    return null;
  }
}
