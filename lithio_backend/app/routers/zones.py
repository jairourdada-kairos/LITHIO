"""Zonas del campus («Estoy en: Parque Tecnológico»).

Solo sirven para contar qué conductores están cerca y para que el pedido
Urgente prefiera a uno de la misma zona; las tarifas salen de las rutas.
El administrador las agrega, renombra, ordena o desactiva desde el panel.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import require_admin
from ..database import get_db
from ..models import Zone

router = APIRouter(prefix="/api", tags=["zonas"])


class ZoneIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    active: bool = True
    sort_order: Optional[int] = None


class ZoneUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    active: Optional[bool] = None
    sort_order: Optional[int] = None


def serialize_zone(zone: Zone) -> dict:
    return {"id": zone.id, "name": zone.name, "active": bool(zone.active), "sort_order": zone.sort_order}


def active_zone_names(db: Session) -> list[str]:
    return [name for (name,) in db.query(Zone.name).filter(Zone.active.is_(True)).order_by(Zone.sort_order, Zone.id)]


def resolve_zone(db: Session, name: str | None) -> str | None:
    """Nombre oficial de una zona activa (sin importar mayúsculas); 400 si no existe."""
    if name is None or not name.strip():
        return None
    wanted = name.strip().casefold()
    for zone_name in active_zone_names(db):
        if zone_name.casefold() == wanted:
            return zone_name
    raise HTTPException(status_code=400, detail="Esa zona no existe. Elige una de la lista.")


def _name_taken(db: Session, name: str, exclude_id: int | None = None) -> bool:
    wanted = name.strip().casefold()
    return any(
        zone.name.casefold() == wanted and zone.id != exclude_id
        for zone in db.query(Zone).all()
    )


@router.get("/zones")
def list_zones(db: Session = Depends(get_db)):
    """Zonas activas, en el orden que fijó el administrador."""
    zones = db.query(Zone).filter(Zone.active.is_(True)).order_by(Zone.sort_order, Zone.id).all()
    return [serialize_zone(zone) for zone in zones]


@router.get("/admin/zones", dependencies=[Depends(require_admin)])
def admin_list_zones(db: Session = Depends(get_db)):
    return [serialize_zone(zone) for zone in db.query(Zone).order_by(Zone.sort_order, Zone.id).all()]


@router.post("/admin/zones", status_code=201, dependencies=[Depends(require_admin)])
def admin_create_zone(data: ZoneIn, db: Session = Depends(get_db)):
    name = data.name.strip()
    if _name_taken(db, name):
        raise HTTPException(status_code=409, detail="Ya existe una zona con ese nombre.")
    if data.sort_order is None:
        last = db.query(Zone.sort_order).order_by(Zone.sort_order.desc()).first()
        order = (last[0] + 1) if last else 0
    else:
        order = data.sort_order
    zone = Zone(name=name, active=data.active, sort_order=order)
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return serialize_zone(zone)


@router.put("/admin/zones/{zone_id}", dependencies=[Depends(require_admin)])
def admin_update_zone(zone_id: int, data: ZoneUpdate, db: Session = Depends(get_db)):
    zone = db.get(Zone, zone_id)
    if not zone:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    if data.name is not None:
        name = data.name.strip()
        if _name_taken(db, name, exclude_id=zone.id):
            raise HTTPException(status_code=409, detail="Ya existe una zona con ese nombre.")
        zone.name = name
    if data.active is not None:
        zone.active = data.active
    if data.sort_order is not None:
        zone.sort_order = data.sort_order
    db.commit()
    db.refresh(zone)
    return serialize_zone(zone)


@router.delete("/admin/zones/{zone_id}", dependencies=[Depends(require_admin)])
def admin_delete_zone(zone_id: int, db: Session = Depends(get_db)):
    zone = db.get(Zone, zone_id)
    if not zone:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    db.delete(zone)
    db.commit()
    return {"message": "Zona eliminada"}
