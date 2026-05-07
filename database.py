import os
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Boolean, Text
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime

# Usa SQLite para desenvolvimento local, mas usa a variável DATABASE_URL se estiver no Render
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./cloud_db.sqlite3")
if SQLALCHEMY_DATABASE_URL.startswith("postgres://"):
    SQLALCHEMY_DATABASE_URL = SQLALCHEMY_DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, 
    connect_args={"check_same_thread": False} if "sqlite" in SQLALCHEMY_DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class SyncedSale(Base):
    __tablename__ = "synced_sales"
    id = Column(Integer, primary_key=True, index=True)
    cnpj = Column(String(20), index=True)
    local_id = Column(Integer)
    total = Column(Float)
    date = Column(String(50))
    itens_json = Column(Text)
    synced_at = Column(DateTime, default=datetime.utcnow)

class SyncedProduct(Base):
    __tablename__ = "synced_products"
    id = Column(Integer, primary_key=True, index=True)
    cnpj = Column(String(20), index=True)
    local_code = Column(String(50))
    name = Column(String(100))
    price = Column(Float)
    stock = Column(Float)
    synced_at = Column(DateTime, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
