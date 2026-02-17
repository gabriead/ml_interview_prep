import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export function ChatInterface({
  messages,
  input,
  setInput,
  isSending,
  onSend,
  topics,
  currentTopic,
  onTopicChange,
  isTopicSwitching,
  onIngest,
  isIngesting,
  onExport,
  isExporting,
  onReset,
  isResetting,
  error,
}) {
  const onSubmit = (event) => {
    event.preventDefault();
    onSend();
  };

  return (
    <section className="chat-panel">
      <header className="panel-head">
        <div className="panel-title-wrap">
          <h2>Local Tutor Chat</h2>
          <p className="active-topic">Active Topic: {currentTopic}</p>
        </div>
        <div className="panel-actions">
          <label className="topic-picker">
            <span>Jump Topic</span>
            <select
              value={currentTopic}
              onChange={(event) => onTopicChange(event.target.value)}
              disabled={isTopicSwitching || isSending || isIngesting}
            >
              {topics.map((topic) => (
                <option key={topic} value={topic}>
                  {topic}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="ghost-btn" onClick={onReset} disabled={isResetting}>
            {isResetting ? 'Resetting...' : 'Start Fresh'}
          </button>
          <button type="button" className="ghost-btn" onClick={onExport} disabled={isExporting}>
            {isExporting ? 'Exporting...' : 'Export Context'}
          </button>
          <button type="button" className="ghost-btn" onClick={onIngest} disabled={isIngesting}>
            {isIngesting ? 'Indexing...' : 'Reindex Curriculum'}
          </button>
        </div>
      </header>

      <div className="chat-log">
        {messages.map((msg) => (
          <article key={msg.id} className={`bubble ${msg.role}`}>
            <p className="bubble-role">
              {msg.role === 'assistant' ? 'Tutor' : msg.role === 'system' ? 'System' : 'You'}
            </p>
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
            {msg.meta && (
              <p className="bubble-meta">
                Topic: {msg.meta.topic}
                {typeof msg.meta.mastery_score === 'number'
                  ? ` | Mastery: ${(msg.meta.mastery_score * 100).toFixed(1)}%`
                  : ''}
              </p>
            )}
          </article>
        ))}
        {isSending && <p className="typing">Model is thinking...</p>}
      </div>

      {error ? <p className="error-box">{error}</p> : null}

      <form className="chat-input" onSubmit={onSubmit}>
        <textarea
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Answer the current question or ask for a deeper probe..."
          rows={3}
          disabled={isSending}
        />
        <button type="submit" disabled={isSending || !input.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
