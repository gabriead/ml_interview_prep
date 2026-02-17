import React from 'react';
import {
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';

export function MasteryRadar({ masteryItems }) {
  const MAX_RADAR_TOPICS = 12;
  const selected = [...masteryItems]
    .sort((a, b) => a.mastery - b.mastery || a.topic.localeCompare(b.topic))
    .slice(0, MAX_RADAR_TOPICS);

  const data = selected.map((item) => ({
    topic: item.topic.length > 20 ? `${item.topic.slice(0, 20)}...` : item.topic,
    mastery: Number((item.mastery * 100).toFixed(2)),
    fullTopic: item.topic,
  }));

  return (
    <section className="radar-panel">
      <header className="panel-head">
        <h2>Mastery Radar</h2>
      </header>
      {masteryItems.length > MAX_RADAR_TOPICS ? (
        <p className="radar-note">
          Showing the {MAX_RADAR_TOPICS} weakest topics out of {masteryItems.length}.
        </p>
      ) : null}

      {data.length === 0 ? (
        <p className="empty-state">No mastery data yet. Chat with the tutor to build your profile.</p>
      ) : (
        <div className="radar-wrap">
          <ResponsiveContainer width="100%" height={340}>
            <RadarChart cx="50%" cy="50%" outerRadius="74%" data={data}>
              <PolarGrid />
              <PolarAngleAxis dataKey="topic" />
              <PolarRadiusAxis angle={30} domain={[0, 100]} tickCount={6} />
              <Radar
                name="Mastery"
                dataKey="mastery"
                stroke="#0f766e"
                fill="#14b8a6"
                fillOpacity={0.45}
              />
              <Tooltip
                formatter={(value) => [`${value}%`, 'Mastery']}
                labelFormatter={(_, payload) => payload?.[0]?.payload?.fullTopic ?? ''}
              />
            </RadarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
