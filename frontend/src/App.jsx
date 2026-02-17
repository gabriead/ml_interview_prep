import React, { useEffect, useState } from 'react';
import { api } from './api/client';
import { ChatInterface } from './components/ChatInterface';
import { MasteryRadar } from './components/MasteryRadar';
import { ModeToggle } from './components/ModeToggle';

let nextId = 1;

const CURRICULUM_TOPICS = [
  '1. Intuition Layer - "Why, not just how"',
  '2. Loss Functions (Regression + Classification + LLMs)',
  '3. Optimization (GD, SGD, Momentum, RMSprop, Adam, Schedules)',
  '4. Metrics Refresher',
  '5. Transformer Architecture (From Tokens to Text)',
  '6. Attention Mechanisms & Optimizations',
  '7. Advanced Components (RMSNorm, RoPE, SwiGLU, MoE)',
  '8. Decoding (Temperature, Top-k, Top-p, Beam Search)',
  '9. Training & Fine-Tuning',
  '10. Alignment (RLHF/PPO, Reward Models, DPO)',
  '11. Inference & Deployment',
  '12. Distributed Training & Scaling',
  '13. Tool Calling (Sync + Async "Production" Loops)',
  '14. Multimodal Models & Document AI',
  '15. RAG (Retrieval-Augmented Generation) - Foundations',
  '16. Advanced Retrieval Architectures',
  '17. Applied RAG Evaluation + Failure Modes',
  '18. Knowlix-Specific Applied Section',
];

function createMessage(role, content, meta = null) {
  const id = nextId;
  nextId += 1;
  return { id, role, content, meta };
}

function defaultAssistantMessage(mode) {
  if (mode === 'interview') {
    return 'Interview mode ready. Continue your last interview thread or reindex to start a new curriculum-guided sequence.';
  }
  return 'Practice mode ready. Continue your last tutoring thread or reindex to start from the first curriculum topic.';
}

function initialMessagesByMode() {
  return {
    practice: [createMessage('assistant', defaultAssistantMessage('practice'))],
    interview: [createMessage('assistant', defaultAssistantMessage('interview'))],
  };
}

function mapPersistedMessages(messages, mode) {
  if (!Array.isArray(messages) || messages.length === 0) {
    return [createMessage('assistant', defaultAssistantMessage(mode))];
  }

  return messages.map((message) =>
    createMessage(
      message.role,
      message.content,
      message.topic
        ? {
            topic: message.topic,
          }
        : null
    )
  );
}

function inferLatestTopic(messages, fallback) {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const topic = messages[index]?.meta?.topic;
    if (typeof topic === 'string' && topic.trim()) {
      return topic;
    }
  }
  return fallback;
}

export default function App() {
  const [mode, setMode] = useState('practice');
  const [messagesByMode, setMessagesByMode] = useState(() => initialMessagesByMode());
  const [currentTopicByMode, setCurrentTopicByMode] = useState({
    practice: CURRICULUM_TOPICS[0],
    interview: CURRICULUM_TOPICS[0],
  });
  const [masteryItems, setMasteryItems] = useState([]);
  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [isIngesting, setIsIngesting] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [isTopicSwitching, setIsTopicSwitching] = useState(false);
  const [error, setError] = useState('');
  const messages = messagesByMode[mode] ?? [];
  const currentTopic = currentTopicByMode[mode] ?? CURRICULUM_TOPICS[0];

  const fetchMastery = async () => {
    try {
      const response = await api.get('/api/mastery');
      setMasteryItems(response.data.items ?? []);
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Failed to load mastery dashboard.');
    }
  };

  const hydrateSession = async () => {
    try {
      const response = await api.get('/api/session/resume');
      const activeMode = response.data.active_mode ?? 'practice';
      const nextMessagesByMode = {
        practice: mapPersistedMessages(response.data.practice_messages ?? [], 'practice'),
        interview: mapPersistedMessages(response.data.interview_messages ?? [], 'interview'),
      };
      setMessagesByMode(nextMessagesByMode);
      setCurrentTopicByMode({
        practice: inferLatestTopic(nextMessagesByMode.practice, CURRICULUM_TOPICS[0]),
        interview: inferLatestTopic(nextMessagesByMode.interview, CURRICULUM_TOPICS[0]),
      });
      setMode(activeMode);
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Failed to restore previous session state.');
    }
  };

  useEffect(() => {
    hydrateSession();
    fetchMastery();
  }, []);

  const persistActiveMode = async (nextMode) => {
    try {
      await api.put('/api/session/active-mode', { mode: nextMode });
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Mode changed locally, but persistence failed.');
    }
  };

  const handleModeToggle = (nextMode) => {
    setMode(nextMode);
    setError('');
    persistActiveMode(nextMode);
  };

  const handleIngest = async () => {
    const currentMode = mode;
    setError('');
    setIsIngesting(true);
    try {
      const response = await api.post('/api/ingest', {}, { timeout: 15 * 60 * 1000 });
      const { documents_indexed: chunks, topics_synced: topics, first_topic: firstTopic } = response.data;
      setCurrentTopicByMode((prev) => ({
        ...prev,
        [currentMode]: firstTopic || prev[currentMode],
      }));
      setMessagesByMode((prev) => ({
        ...prev,
        [currentMode]: [
          ...(prev[currentMode] ?? []),
          createMessage(
            'assistant',
            `Curriculum indexed successfully. Parsed **${chunks} chunks** and synced **${topics} topics**. Starting with **${firstTopic}**.`
          ),
        ],
      }));
      await fetchMastery();

      try {
        const starter = await api.post(
          '/api/session/start',
          { mode: currentMode, topic: firstTopic },
          { timeout: 2 * 60 * 1000 }
        );
        setMessagesByMode((prev) => ({
          ...prev,
          [currentMode]: [
            ...(prev[currentMode] ?? []),
            createMessage('assistant', starter.data.reply, {
              topic: starter.data.topic,
            }),
          ],
        }));
        setCurrentTopicByMode((prev) => ({
          ...prev,
          [currentMode]: starter.data.topic || firstTopic || prev[currentMode],
        }));
      } catch (starterErr) {
        setMessagesByMode((prev) => ({
          ...prev,
          [currentMode]: [
            ...(prev[currentMode] ?? []),
            createMessage(
              'assistant',
              `Let us begin with **${firstTopic}**. In 2-3 sentences, explain what this topic means and why it matters in production ML.`
            ),
          ],
        }));
      }
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Ingestion failed. Check backend logs and file paths.');
    } finally {
      setIsIngesting(false);
    }
  };

  const handleExport = async () => {
    setError('');
    setIsExporting(true);
    try {
      const response = await api.get('/api/session/dump', {
        params: { format: 'markdown' },
        responseType: 'blob',
        timeout: 2 * 60 * 1000,
      });

      const blob = new Blob([response.data], { type: 'text/markdown;charset=utf-8' });
      const url = window.URL.createObjectURL(blob);
      const contentDisposition = response.headers?.['content-disposition'] ?? '';
      const match = /filename=\"?([^\";]+)\"?/.exec(contentDisposition);
      const filename = match?.[1] ?? 'ml_tutor_conversation_dump.md';

      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Conversation export failed.');
    } finally {
      setIsExporting(false);
    }
  };

  const handleResetSession = async () => {
    setError('');
    setIsResetting(true);
    try {
      const response = await api.post('/api/session/reset', { mode: 'all' });
      const activeMode = response.data.active_mode ?? 'practice';
      setMessagesByMode(initialMessagesByMode());
      setCurrentTopicByMode({
        practice: CURRICULUM_TOPICS[0],
        interview: CURRICULUM_TOPICS[0],
      });
      setMode(activeMode);
      setInput('');
      await fetchMastery();
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Session reset failed.');
    } finally {
      setIsResetting(false);
    }
  };

  const handleTopicChange = async (selectedTopic) => {
    if (!selectedTopic || isTopicSwitching || isSending || isIngesting) return;

    const currentMode = mode;
    const modeMessages = messagesByMode[currentMode] ?? [];
    const chatHistory = modeMessages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .map((m) => ({ role: m.role, content: m.content }));

    setError('');
    setIsTopicSwitching(true);
    setCurrentTopicByMode((prev) => ({
      ...prev,
      [currentMode]: selectedTopic,
    }));
    setMessagesByMode((prev) => ({
      ...prev,
      [currentMode]: [
        ...(prev[currentMode] ?? []),
        createMessage('system', `Switching topic to: **${selectedTopic}**...`, {
          topic: selectedTopic,
        }),
      ],
    }));

    try {
      const response = await api.post('/api/chat', {
        message: `/topic ${selectedTopic}`,
        mode: currentMode,
        chat_history: chatHistory,
      });

      setMessagesByMode((prev) => ({
        ...prev,
        [currentMode]: [
          ...(prev[currentMode] ?? []),
          createMessage('assistant', response.data.reply, {
            topic: response.data.topic || selectedTopic,
            mastery_score: response.data.mastery_score,
          }),
        ],
      }));
      setCurrentTopicByMode((prev) => ({
        ...prev,
        [currentMode]: response.data.topic || selectedTopic,
      }));
      await fetchMastery();
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Topic switch failed.');
    } finally {
      setIsTopicSwitching(false);
    }
  };

  const handleSend = async () => {
    const currentMode = mode;
    const trimmed = input.trim();
    if (!trimmed || isSending) return;

    const modeMessages = messagesByMode[currentMode] ?? [];
    const chatHistory = modeMessages
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .map((m) => ({ role: m.role, content: m.content }));

    setError('');
    setIsSending(true);
    setInput('');
    setMessagesByMode((prev) => ({
      ...prev,
      [currentMode]: [...(prev[currentMode] ?? []), createMessage('user', trimmed)],
    }));

    try {
      const response = await api.post('/api/chat', {
        message: trimmed,
        mode: currentMode,
        chat_history: chatHistory,
      });

      setMessagesByMode((prev) => ({
        ...prev,
        [currentMode]: [
          ...(prev[currentMode] ?? []),
          createMessage('assistant', response.data.reply, {
            topic: response.data.topic,
            mastery_score: response.data.mastery_score,
          }),
        ],
      }));
      setCurrentTopicByMode((prev) => ({
        ...prev,
        [currentMode]: response.data.topic || prev[currentMode],
      }));

      await fetchMastery();
    } catch (err) {
      setError(err.response?.data?.detail ?? 'Chat request failed.');
    } finally {
      setIsSending(false);
    }
  };

  return (
    <main className="layout">
      <section className="top-banner">
        <p className="brand">Knowlix Interview Studio</p>
        <h1>ML Tutor + Mock Interview Dashboard</h1>
        <ModeToggle mode={mode} onToggle={handleModeToggle} />
      </section>

      <section className="content-grid">
        <ChatInterface
          messages={messages}
          input={input}
          setInput={setInput}
          isSending={isSending}
          onSend={handleSend}
          topics={CURRICULUM_TOPICS}
          currentTopic={currentTopic}
          onTopicChange={handleTopicChange}
          isTopicSwitching={isTopicSwitching}
          onIngest={handleIngest}
          isIngesting={isIngesting}
          onExport={handleExport}
          isExporting={isExporting}
          onReset={handleResetSession}
          isResetting={isResetting}
          error={error}
        />

        <MasteryRadar masteryItems={masteryItems} />
      </section>
    </main>
  );
}
