import uuid
from typing import Optional, Dict
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.store_setting import StoreSetting, PharmacySetting


class StoreSettingRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_value(self, key: str, default: Optional[str] = None, pharmacy_id: Optional[uuid.UUID] = None) -> Optional[str]:
        if pharmacy_id is not None:
            stmt = select(PharmacySetting).where(PharmacySetting.pharmacy_id == pharmacy_id, PharmacySetting.key == key)
            ps = self.db.scalars(stmt).first()
            if ps:
                return ps.value
        setting = self.db.get(StoreSetting, key)
        return setting.value if setting else default

    def set_value(self, key: str, value: str, pharmacy_id: Optional[uuid.UUID] = None) -> object:
        if pharmacy_id is not None:
            stmt = select(PharmacySetting).where(PharmacySetting.pharmacy_id == pharmacy_id, PharmacySetting.key == key)
            ps = self.db.scalars(stmt).first()
            if not ps:
                ps = PharmacySetting(pharmacy_id=pharmacy_id, key=key, value=value)
                self.db.add(ps)
            else:
                ps.value = value
            self.db.commit()
            self.db.refresh(ps)
            return ps

        setting = self.db.get(StoreSetting, key)
        if not setting:
            setting = StoreSetting(key=key, value=value)
            self.db.add(setting)
        else:
            setting.value = value
        self.db.commit()
        self.db.refresh(setting)
        return setting

    def get_all(self, pharmacy_id: Optional[uuid.UUID] = None) -> Dict[str, str]:
        if pharmacy_id is not None:
            stmt = select(PharmacySetting).where(PharmacySetting.pharmacy_id == pharmacy_id)
            settings = self.db.scalars(stmt).all()
            return {s.key: s.value for s in settings}
        stmt = select(StoreSetting)
        settings = self.db.scalars(stmt).all()
        return {s.key: s.value for s in settings}
