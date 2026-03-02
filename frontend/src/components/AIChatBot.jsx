import { useState, useRef, useEffect } from 'react';
import { Bot, Send, Sparkles, User, Loader2 } from 'lucide-react';
import { sendChatMessage } from '../api/client';

const SUGGESTIONS = [
  'What is the current threat level?',
  'How many counterfeits were detected?',
  'Are there any active crises?',
  'Summarize today\'s security threats',
];

export default function AIChatBot() {
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        'Hello! I\'m your AI Command Center assistant. Ask me anything about counterfeit detection, domain monitoring, ambush marketing, or sentiment analysis.',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const send = async (text) => {
    const msg = (text || input).trim();
    if (!msg || loading) return;
    setInput('');

    const userMsg = { role: 'user', content: msg };
    setMessages((prev) => [...prev, userMsg]);
    setLoading(true);

    try {
      // Build history from prior messages (skip the initial greeting)
      const history = [...messages.slice(1), userMsg].map((m) => ({
        role: m.role,
        content: m.content,
      }));
      const data = await sendChatMessage(msg, history);
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.reply },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: 'Sorry, something went wrong. Please try again.',
        },
      ]);
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

  const onKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  };

  return (
    <div className="glass-card rounded-xl flex flex-col h-full max-h-[350px] sm:max-h-[420px] border border-indigo-200">
      {/* Header */}
      <div className="flex items-center gap-2 px-4 py-3 border-b border-gray-200">
        <div className="relative">
          <Bot className="w-4 h-4 text-indigo-400" />
          <Sparkles className="w-2.5 h-2.5 text-yellow-400 absolute -top-1 -right-1.5" />
        </div>
        <span className="text-xs font-semibold text-indigo-500 uppercase tracking-wider">
          AI Assistant
        </span>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3 scrollbar-thin">
        {messages.map((m, i) => (
          <div key={i} className={`flex gap-2 ${m.role === 'user' ? 'justify-end' : ''}`}>
            {m.role === 'assistant' && (
              <div className="w-6 h-6 rounded-full bg-indigo-500/20 flex items-center justify-center shrink-0 mt-0.5">
                <Bot className="w-3 h-3 text-indigo-400" />
              </div>
            )}
            <div
              className={`max-w-[85%] rounded-lg px-3 py-2 text-xs leading-relaxed whitespace-pre-wrap ${
                m.role === 'user'
                  ? 'bg-coke-red/15 text-gray-700'
                  : 'bg-gray-100 text-gray-600'
              }`}
            >
              {m.content}
            </div>
            {m.role === 'user' && (
              <div className="w-6 h-6 rounded-full bg-coke-red/20 flex items-center justify-center shrink-0 mt-0.5">
                <User className="w-3 h-3 text-red-400" />
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex gap-2">
            <div className="w-6 h-6 rounded-full bg-indigo-500/20 flex items-center justify-center shrink-0">
              <Bot className="w-3 h-3 text-indigo-400" />
            </div>
            <div className="bg-gray-100 rounded-lg px-3 py-2 flex items-center gap-1.5">
              <Loader2 className="w-3 h-3 text-indigo-400 animate-spin" />
              <span className="text-xs text-gray-500">Thinking…</span>
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Suggestions — only show when conversation is short */}
      {messages.length <= 2 && !loading && (
        <div className="px-4 pb-2 flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              onClick={() => send(s)}
              className="px-2 py-1 rounded-md bg-gray-100 text-[10px] text-gray-500 hover:bg-gray-200 hover:text-gray-700 transition-colors"
            >
              {s}
            </button>
          ))}
        </div>
      )}

      {/* Input */}
      <div className="px-3 py-2 border-t border-gray-200">
        <div className="flex items-center gap-2 bg-gray-100 rounded-lg px-3 py-1.5">
          <input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKey}
            placeholder="Ask about your data…"
            className="flex-1 bg-transparent text-xs text-gray-700 placeholder-gray-400 outline-none"
            disabled={loading}
          />
          <button
            onClick={() => send()}
            disabled={!input.trim() || loading}
            className="p-1 rounded hover:bg-gray-200 disabled:opacity-30 transition-colors"
          >
            <Send className="w-3.5 h-3.5 text-indigo-400" />
          </button>
        </div>
      </div>
    </div>
  );
}
