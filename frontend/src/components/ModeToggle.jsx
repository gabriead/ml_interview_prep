import React from 'react';

export function ModeToggle({ mode, onToggle }) {
  const isPractice = mode === 'practice';

  return (
    <div className="mode-toggle-wrap">
      <button
        type="button"
        className={`mode-toggle ${isPractice ? 'practice' : 'interview'}`}
        onClick={() => onToggle(isPractice ? 'interview' : 'practice')}
        aria-label="Toggle mode"
      >
        <span className="mode-pill" />
        <span className={`mode-label left ${isPractice ? 'active' : ''}`}>Practice Mode</span>
        <span className={`mode-label right ${!isPractice ? 'active' : ''}`}>Interview Mode</span>
      </button>
    </div>
  );
}
