"""The city list (models.City): read by every city picker, managed by
admins and managers on the Cities screen (frontend pages/Cities.jsx), so a
new city reaches the website and the installed phone apps without a new
app version."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app import models, schemas
from app.audit import audit, changes_since, snapshot
from app.auth import require_role
from app.db import get_db

router = APIRouter(prefix="/api", tags=["cities"])

_managers = require_role(models.Role.admin, models.Role.manager)


@router.get("/cities", response_model=list[schemas.CityOut])
def list_cities(db: Session = Depends(get_db)) -> list[models.City]:
    """Public, no auth: the register and profile screens and the public
    providers pages need it before anyone signs in. Hidden cities are
    included (is_active False) so a value already stored on a user or event
    still shows its name; pickers offer only the active ones."""
    return db.query(models.City).order_by(models.City.name_ar).all()


def _name_taken(db: Session, body_ar: str | None, body_he: str | None, exclude_key: str | None = None) -> bool:
    query = db.query(models.City.key)
    if exclude_key:
        query = query.filter(models.City.key != exclude_key)
    conditions = []
    if body_ar:
        conditions.append(func.lower(models.City.name_ar) == body_ar.lower())
    if body_he:
        conditions.append(func.lower(models.City.name_he) == body_he.lower())
    return bool(conditions) and query.filter(or_(*conditions)).first() is not None


@router.post("/cities", response_model=schemas.CityOut, status_code=201)
def create_city(
    body: schemas.CityCreate,
    user: models.User = Depends(_managers),
    db: Session = Depends(get_db),
) -> models.City:
    name_ar, name_he = body.name_ar.strip(), body.name_he.strip()
    if _name_taken(db, name_ar, name_he):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="city_exists")
    # A generated key, not one built from the name: names get corrected
    # later, while the key is stored on every user/event/venue that picks it.
    city = models.City(key=f"city_{uuid.uuid4().hex[:8]}", name_ar=name_ar, name_he=name_he, is_active=True)
    db.add(city)
    audit(db, user, "city.create", "city", city.key, label=name_ar, meta={"name_he": name_he})
    db.commit()
    db.refresh(city)
    return city


@router.put("/cities/{key}", response_model=schemas.CityOut)
def update_city(
    key: str,
    body: schemas.CityUpdate,
    user: models.User = Depends(_managers),
    db: Session = Depends(get_db),
) -> models.City:
    city = db.get(models.City, key)
    if city is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="city_not_found")
    fields = body.model_dump(exclude_unset=True, exclude_none=True)
    for name in ("name_ar", "name_he"):
        if name in fields:
            fields[name] = fields[name].strip()
    if _name_taken(db, fields.get("name_ar"), fields.get("name_he"), exclude_key=key):
        raise HTTPException(status.HTTP_409_CONFLICT, detail="city_exists")
    before = snapshot(city, fields.keys())
    for name, value in fields.items():
        setattr(city, name, value)
    changes = changes_since(before, city)
    if changes:
        audit(db, user, "city.update", "city", city.key, label=city.name_ar, changes=changes)
    db.commit()
    db.refresh(city)
    return city
