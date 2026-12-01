/**
 * useRideCenter.ts — Estado de viajes en tiempo real de la sesión
 *
 * - Restaura el viaje activo al abrir la app (GET /api/rides/active).
 * - Conductor: mantiene la bandeja de solicitudes nuevas (NEW_RIDE_REQUEST)
 *   y la recarga al reconectar.
 * - Aplica RIDE_STATUS_UPDATED y ACTIVE_RIDE_SYNC para que la pantalla
 *   siempre refleje el estado real del backend.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { apiService } from '../services/api';
import { hapticAlert, hapticSuccess } from '../services/haptics';
import { placeName } from '../utils/text';
import { wsService, WSMessage } from '../services/websocket';
import type { SessionRole } from '../services/session';
import type { Ride, RideStatus } from '../types';

const TERMINAL: RideStatus[] = ['cancelado', 'rechazado'];
const CONTACT_STATUSES: RideStatus[] = ['aceptado', 'en_camino', 'en_curso'];

export interface RideNotice {
  title: string;
  message: string;
  tone: 'info' | 'success' | 'warning';
}

const PASSENGER_NOTICES: Partial<Record<RideStatus, RideNotice>> = {
  aceptado: { title: 'Viaje aceptado', message: 'Tu conductor aceptó el viaje y va por ti.', tone: 'success' },
  en_camino: { title: 'Conductor en camino', message: 'Tu conductor está llegando al punto de encuentro.', tone: 'info' },
  en_curso: { title: 'Viaje en curso', message: 'Buen viaje. Llegarás a tu destino en breve.', tone: 'info' },
  completado: { title: 'Llegaste a tu destino', message: 'Califica el viaje: cuéntale al conductor cómo te fue.', tone: 'success' },
  rechazado: { title: 'Solicitud rechazada', message: 'El conductor no pudo tomar tu viaje. Elige otro conductor.', tone: 'warning' },
  cancelado: { title: 'Viaje cancelado', message: 'El viaje fue cancelado.', tone: 'warning' },
};

const EXPIRED_NOTICE: RideNotice = {
  title: 'Tu solicitud venció',
  message: 'El conductor no respondió a tiempo. No se te cobró nada: pide otra moto.',
  tone: 'warning',
};
const EXPIRED_DRIVER_NOTICE: RideNotice = {
  title: 'Solicitud vencida',
  message: 'No respondiste a tiempo y el pasajero buscará otra moto.',
  tone: 'warning',
};

export function useRideCenter(userId: number, role: SessionRole) {
  const [activeRide, setActiveRide] = useState<Ride | null>(null);
  const [requests, setRequests] = useState<Ride[]>([]);
  const [notice, setNotice] = useState<RideNotice | null>(null);
  const [connected, setConnected] = useState(wsService.isConnected());
  const activeRef = useRef<Ride | null>(null);
  const updatingRef = useRef(false);
  const mountedRef = useRef(true);
  const sessionRef = useRef({ userId, role });
  activeRef.current = activeRide;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [ride, pending] = await Promise.all([
        apiService.getActiveRide(userId, role),
        role === 'conductor' ? apiService.getPendingRequests(userId) : Promise.resolve([]),
      ]);
      if (
        !mountedRef.current ||
        sessionRef.current.userId !== userId ||
        sessionRef.current.role !== role
      ) {
        return;
      }
      setActiveRide(ride);
      setRequests(pending);
    } catch {
      // Sin conexión: se vuelve a intentar al reconectar el WebSocket.
    }
  }, [userId, role]);

  const belongsToSession = useCallback(
    (ride: { passenger_id: number; driver_id: number }) =>
      role === 'pasajero' ? ride.passenger_id === userId : ride.driver_id === userId,
    [userId, role]
  );

  useEffect(() => {
    if (sessionRef.current.userId !== userId || sessionRef.current.role !== role) {
      sessionRef.current = { userId, role };
      updatingRef.current = false;
      setActiveRide(null);
      setRequests([]);
      setNotice(null);
    }
    void refresh();
    wsService.connect();

    const offStatus = wsService.onStatusChange((isConnected) => {
      setConnected(isConnected);
      if (isConnected) void refresh();
    });

    const offMessages = wsService.subscribe((msg: WSMessage) => {
      if (msg.type === 'NEW_RIDE_REQUEST' && role === 'conductor' && msg.ride) {
        setRequests((prev) => (prev.some((r) => r.id === msg.ride.id) ? prev : [msg.ride, ...prev]));
        hapticAlert();
        setNotice({
          title: 'Nueva solicitud',
          message: `${msg.ride.passenger_name || 'Un pasajero'} quiere ir de ${placeName(msg.ride.origin)} a ${placeName(msg.ride.destination)}.`,
          tone: 'info',
        });
        return;
      }

      if (msg.type === 'RIDE_STATUS_UPDATED' && msg.ride && belongsToSession(msg.ride)) {
        const ride: Ride = msg.ride;
        setRequests((prev) => prev.filter((r) => r.id !== ride.id || ride.status === 'solicitado'));
        const current = activeRef.current;
        if (TERMINAL.includes(ride.status)) {
          if (current?.id === ride.id) setActiveRide(null);
        } else if (role === 'pasajero' || ride.status !== 'solicitado') {
          // Conserva los datos de pago que solo llegan por HTTP.
          setActiveRide(current?.id === ride.id ? { ...current, ...ride } : ride);
          // Al aceptarse llegan por HTTP el teléfono del otro y los datos de pago.
          if (CONTACT_STATUSES.includes(ride.status) && !current?.counterpart_phone) void refresh();
        }
        if (msg.reason === 'reasignado') {
          // Pedido urgente: nadie respondió en 60 s y pasó a otro conductor.
          setNotice(
            role === 'pasajero'
              ? { title: 'Buscando otra moto', message: `${ride.driver_name || 'Otro conductor'} recibió tu pedido urgente.`, tone: 'info' }
              : { title: 'Pedido reasignado', message: 'No respondiste en 60 s y el pedido urgente pasó a otro conductor.', tone: 'warning' }
          );
        } else if (msg.reason === 'sin_conductores') {
          setNotice(
            role === 'pasajero'
              ? { title: 'No encontramos moto', message: 'Ningún conductor pudo tomar tu pedido. No se te cobró nada: inténtalo en un momento.', tone: 'warning' }
              : EXPIRED_DRIVER_NOTICE
          );
        } else if (msg.reason === 'vencido') {
          // Nadie respondió a tiempo: el servidor canceló la solicitud y devolvió lo retenido.
          setNotice(role === 'pasajero' ? EXPIRED_NOTICE : EXPIRED_DRIVER_NOTICE);
        } else if (role === 'pasajero' && PASSENGER_NOTICES[ride.status]) {
          // Vibra solo al cambiar de estado, no en cada actualización del mismo.
          if (current?.status !== ride.status) hapticSuccess();
          setNotice(PASSENGER_NOTICES[ride.status]!);
        }
        return;
      }

      if (msg.type === 'RIDE_PAYMENT_UPDATED') {
        const current = activeRef.current;
        if (current && current.id === msg.ride_id) setActiveRide({ ...current, payment_reference: msg.payment_reference });
        if (role === 'conductor') {
          setNotice({ title: 'Pago Móvil enviado', message: `El pasajero anotó la referencia ${msg.payment_reference}. Verifícala en tu banco.`, tone: 'success' });
        }
        return;
      }

      if (msg.type === 'REVIEW_RECEIVED' && role === 'conductor') {
        const stars = '★'.repeat(Number(msg.rating) || 0);
        const comment = typeof msg.comment === 'string' && msg.comment ? ` «${msg.comment.slice(0, 90)}${msg.comment.length > 90 ? '…' : ''}»` : '';
        setNotice({ title: `Nueva reseña ${stars}`, message: `Te calificaron el último viaje.${comment} Míralas todas en Perfil → Mis reseñas.`, tone: 'info' });
        return;
      }

      if (msg.type === 'ACTIVE_RIDE_SYNC') {
        void refresh();
      }
    });

    return () => {
      offStatus();
      offMessages();
    };
  }, [refresh, belongsToSession, role]);

  const updateStatus = useCallback(
    async (ride: Ride, status: RideStatus) => {
      // Un toque repetido mientras viaja la respuesta enviaría un cambio ya aplicado.
      if (updatingRef.current) return { fe_awarded: 0 };
      updatingRef.current = true;
      let result;
      try {
        result = await apiService.updateRideStatus(ride.id, status);
      } catch (error) {
        // El servidor rechazó el cambio: la tarjeta puede estar desactualizada
        // (otro dispositivo o una respuesta perdida). Se vuelve a leer el estado real.
        await refresh();
        throw error;
      } finally {
        updatingRef.current = false;
      }
      if (!mountedRef.current) return result;
      setRequests((prev) => prev.filter((r) => r.id !== ride.id));
      if (TERMINAL.includes(status)) {
        if (activeRef.current?.id === ride.id) setActiveRide(null);
      } else {
        setActiveRide({ ...(activeRef.current?.id === ride.id ? activeRef.current : ride), status });
        if (CONTACT_STATUSES.includes(status) && !activeRef.current?.counterpart_phone) void refresh();
      }
      return result;
    },
    [refresh]
  );

  return {
    activeRide,
    setActiveRide,
    requests,
    notice,
    clearNotice: () => setNotice(null),
    connected,
    refresh,
    updateStatus,
  };
}
