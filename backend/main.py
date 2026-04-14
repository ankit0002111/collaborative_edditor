import asyncio
import traceback
from fastapi import FastAPI, WebSocket, Depends, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import y_py as Y
from ypy_websocket import WebsocketProvider

from models import Base, DocumentDB

# --- Database Setup ---
DATABASE_URL = "postgresql://postgres:12345@localhost/edditor"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- In-memory Y.Doc store ---
ydoc_store: dict[str, Y.YDoc] = {}

app = FastAPI()

# --- CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class FastAPIWebSocketWrapper:
    """
    Wraps FastAPI WebSocket for ypy-websocket's WebsocketProvider.

    KEY RULE: Only WebsocketProvider calls __anext__ internally via
    `async for message in self._websocket`.
    We must NEVER also iterate over this wrapper from outside — that
    causes the 'two coroutines calling recv()' crash.
    
    Instead, we signal disconnect via the `closed` asyncio.Event.
    """

    def __init__(self, websocket: WebSocket, path: str):
        self._ws = websocket
        self.path = path
        self.closed = asyncio.Event()  # Set when client disconnects

    def __aiter__(self):
        return self

    async def __anext__(self) -> bytes:
        """
        Called ONLY by WebsocketProvider internally.
        Do NOT call this from outside (no second async for loop).
        """
        try:
            msg = await self._ws.receive()

            if msg["type"] == "websocket.disconnect":
                self.closed.set()
                raise StopAsyncIteration

            if msg["type"] == "websocket.receive":
                if msg.get("bytes") is not None:
                    return msg["bytes"]
                elif msg.get("text") is not None:
                    return msg["text"].encode("utf-8")

            # Unknown message type — recurse to get next
            return await self.__anext__()

        except WebSocketDisconnect:
            self.closed.set()
            raise StopAsyncIteration

    async def send(self, message: bytes):
        if self.closed.is_set():
            return
        try:
            await self._ws.send_bytes(message)
        except Exception:
            self.closed.set()


@app.websocket("/ws/{document_id}")
async def websocket_endpoint(
    websocket: WebSocket,
    document_id: str,
    db: Session = Depends(get_db),
):
    await websocket.accept()
    print(f"[{document_id}] Client connected.")

    # --- Load or create Y.Doc ---
    if document_id not in ydoc_store:
        ydoc = Y.YDoc()
        ydoc_store[document_id] = ydoc

        db_doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
        if db_doc and db_doc.yjs_state:
            Y.apply_update(ydoc, bytes(db_doc.yjs_state))
            print(f"[{document_id}] Loaded state from DB.")
        elif not db_doc:
            new_doc = DocumentDB(id=document_id, yjs_state=None)
            db.add(new_doc)
            db.commit()
            print(f"[{document_id}] New document created in DB.")
    else:
        ydoc = ydoc_store[document_id]
        print(f"[{document_id}] Reusing existing Y.Doc from memory.")

    wrapper = FastAPIWebSocketWrapper(websocket, document_id)

    try:
        async with WebsocketProvider(ydoc, wrapper):
            # Wait here until client disconnects.
            # wrapper.closed is set inside __anext__ on disconnect.
            # DO NOT do `async for _ in wrapper` here — Provider already does that!
            await wrapper.closed.wait()

    except asyncio.CancelledError:
        pass

    except ExceptionGroup as eg:
        for exc in eg.exceptions:
            if not isinstance(exc, StopAsyncIteration):
                print(f"[{document_id}] TaskGroup error:")
                traceback.print_exception(type(exc), exc, exc.__traceback__)

    except Exception as e:
        if "disconnect" not in str(e).lower():
            print(f"[{document_id}] Unexpected error:")
            traceback.print_exc()

    finally:
        # Save Yjs state back to Postgres on disconnect
        db_doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
        if db_doc is not None:
            update = Y.encode_state_as_update(ydoc)
            db_doc.yjs_state = update
            db.commit()
        print(f"[{document_id}] Client disconnected. State saved to DB.")