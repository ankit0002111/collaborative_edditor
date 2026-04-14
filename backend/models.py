from sqlalchemy import Column, String, LargeBinary
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class DocumentDB(Base):
    __tablename__ = "documents"

    # String ID (e.g., "my-collab-doc") for easy routing
    id = Column(String, primary_key=True, index=True)

    # Stores the Yjs binary state as BYTEA in Postgres
    yjs_state = Column(LargeBinary, nullable=True)