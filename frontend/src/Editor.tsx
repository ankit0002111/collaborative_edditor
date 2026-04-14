import { LexicalComposer } from '@lexical/react/LexicalComposer';
import { RichTextPlugin } from '@lexical/react/LexicalRichTextPlugin';
import { ContentEditable } from '@lexical/react/LexicalContentEditable';
import { LexicalErrorBoundary } from '@lexical/react/LexicalErrorBoundary';
import { CollaborationPlugin } from '@lexical/react/LexicalCollaborationPlugin';
import { CollaborationContext } from '@lexical/react/LexicalCollaborationContext';
import type { Provider } from '@lexical/yjs';
import { WebsocketProvider } from 'y-websocket';
import * as Y from 'yjs';
import { EditorTheme } from './EditorTheme';

// ✅ COMPONENT KE BAHAR — sirf ek baar banta hai, re-render pe nahi
const DOCUMENT_ID = "my-collab-doc";
const yjsDocMap = new Map<string, Y.Doc>();

const COLORS = ['#ff5722', '#4caf50', '#2196f3', '#9c27b0', '#ffeb3b'];
const cursorColor = COLORS[Math.floor(Math.random() * COLORS.length)];
const tabId = `Tab-${Math.floor(Math.random() * 9000) + 1000}`;

// ✅ Provider factory bhi bahar — warna har render pe naya WebSocket banta tha
function providerFactory(id: string, yjsDocMap: Map<string, Y.Doc>): Provider {
  let doc = yjsDocMap.get(id);
  if (!doc) {
    doc = new Y.Doc();
    yjsDocMap.set(id, doc);
  }

  const provider = new WebsocketProvider(
    'ws://localhost:8000/ws',
    id,
    doc,
    {
      // ✅ Reconnect settings — agar connection drop ho toh retry karo
      maxBackoffTime: 2500,
      connect: true,
    }
  );

  return provider as unknown as Provider;
}

function onError(error: Error) {
  console.error('Lexical Error:', error);
}

// ✅ initialConfig bhi bahar — object reference stable rehta hai
const initialConfig = {
  namespace: 'CollabEditor',
  theme: EditorTheme,
  onError,
  editorState: null,
};

// ✅ collabContext bhi bahar — warna har render pe naya object banta tha
const collabContext = {
  clientID: 0,
  color: cursorColor,
  isCollabActive: true,
  name: tabId,
  yjsDocMap,
};

export function Editor() {
  return (
    <div className="flex justify-center items-center min-h-screen bg-gray-50 p-4">
      <div className="w-full max-w-4xl bg-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">

        <div className="bg-gray-100 border-b border-gray-200 p-3 text-sm font-semibold text-gray-600 flex justify-between items-center">
          <span>Collaborative Editor</span>
          <span
            className="text-xs px-3 py-1 rounded text-white shadow-sm"
            style={{ backgroundColor: cursorColor }}
          >
            You are: {tabId}
          </span>
        </div>

        <CollaborationContext.Provider value={collabContext}>
          <LexicalComposer initialConfig={initialConfig}>
            <div className="relative p-6 min-h-[500px]">
              <RichTextPlugin
                contentEditable={
                  <ContentEditable className="outline-none min-h-[500px] text-lg" />
                }
                placeholder={
                  <div className="absolute top-6 left-6 text-gray-400 pointer-events-none text-lg">
                    Start typing your document...
                  </div>
                }
                ErrorBoundary={LexicalErrorBoundary}
              />

              <CollaborationPlugin
                id={DOCUMENT_ID}
                providerFactory={providerFactory}
                shouldBootstrap={true}
                username={tabId}
                cursorColor={cursorColor}
              />
            </div>
          </LexicalComposer>
        </CollaborationContext.Provider>

      </div>
    </div>
  );
}