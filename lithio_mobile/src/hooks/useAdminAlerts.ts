/**
 * useAdminAlerts.ts — Avisos flotantes para el administrador
 *
 * El servidor avisa por WebSocket (ADMIN_ALERT) de cada solicitud nueva:
 * recargas y donaciones por Pago Móvil, comprobantes, retiros, pedidos del
 * taller, vales de nota y conductores por verificar. Con la app cerrada llega
 * la notificación push del sistema con el mismo texto (APK).
 *
 * En la web no hay push: si la pestaña está en segundo plano se muestra una
 * notificación del navegador (si el admin dio permiso) y el título de la
 * pestaña cuenta los avisos sin ver: «(2) LITHIO».
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import { wsService } from '../services/websocket';
import type { RideNotice } from './useRideCenter';

const isWeb = Platform.OS === 'web' && typeof document !== 'undefined';

/** Pide permiso de notificaciones del navegador (solo web, solo una vez). */
export function requestWebAlertPermission() {
  if (!isWeb || typeof Notification === 'undefined') return;
  if (Notification.permission === 'default') void Notification.requestPermission().catch(() => {});
}

function showWebNotification(title: string, body: string) {
  if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return;
  try {
    const n = new Notification(title, { body, tag: `lithio-admin-${Date.now()}` });
    n.onclick = () => {
      window.focus();
      n.close();
    };
  } catch {
    // Android Chrome solo permite notificaciones desde un service worker: queda el título de la pestaña.
  }
}

export function useAdminAlerts(isAdmin: boolean) {
  const [notice, setNotice] = useState<RideNotice | null>(null);
  const unseen = useRef(0);
  const baseTitle = useRef(isWeb ? document.title.replace(/^\(\d+\)\s*/, '') : '');

  useEffect(() => {
    if (!isAdmin) {
      setNotice(null);
      return;
    }
    const resetTitle = () => {
      if (!isWeb || document.hidden) return;
      unseen.current = 0;
      document.title = baseTitle.current;
    };
    if (isWeb) document.addEventListener('visibilitychange', resetTitle);
    const unsubscribe = wsService.subscribe((msg) => {
      if (msg.type === 'ADMIN_ALERT' && typeof msg.title === 'string') {
        const body = String(msg.body ?? '');
        setNotice({ title: msg.title, message: body, tone: 'info' });
        if (isWeb && document.hidden) {
          unseen.current += 1;
          document.title = `(${unseen.current}) ${baseTitle.current}`;
          showWebNotification(msg.title, body);
        }
      }
    });
    return () => {
      unsubscribe();
      if (isWeb) document.removeEventListener('visibilitychange', resetTitle);
    };
  }, [isAdmin]);

  const clear = useCallback(() => setNotice(null), []);
  return { notice, clear };
}
