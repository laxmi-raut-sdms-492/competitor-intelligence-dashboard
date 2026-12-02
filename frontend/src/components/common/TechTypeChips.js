// Technology types (sorted by AI on the backend) and the filter chips used on the
// Dashboard chart, its popup and the company page.
import React from 'react';
import { Box, Chip } from '@mui/material';

export const TECH_TYPES = [
  ['Tech area', 'Tech areas'],
  ['Language & framework', 'Languages & frameworks'],
  ['Platform & service', 'Platforms'],
  ['Software tool', 'Tools'],
  ['Hardware', 'Hardware'],
  ['Other', 'Not sorted yet'],
];

export const typeLabel = (type) => (TECH_TYPES.find(([k]) => k === (type || 'Other')) || [])[1];

// items: names (strings) or objects with .name; types: {name: type}
const nameOf = (i) => (typeof i === 'string' ? i : i.name);
export const byType = (items, types, type) =>
  (type === 'All' ? items : items.filter(i => (types[nameOf(i)] || 'Other') === type));

// All + each type that has at least one item (with its count)
const TechTypeChips = ({ items, types, value, onChange, color, sx }) => {
  const counts = {};
  items.forEach(i => { const t = types[nameOf(i)] || 'Other'; counts[t] = (counts[t] || 0) + 1; });
  const options = [['All', 'All', items.length], ...TECH_TYPES.filter(([k]) => counts[k]).map(([k, l]) => [k, l, counts[k]])];
  return (
    <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', mb: 2, ...sx }}>
      {options.map(([key, label, n]) => {
        const on = value === key;
        return (
          <Chip key={key} size="small" clickable onClick={() => onChange(key)} label={`${label} (${n})`}
            sx={{ fontWeight: 600, bgcolor: on ? color : 'var(--surface-2)', color: on ? '#fff' : 'var(--text)',
              border: `1px solid ${on ? color : 'var(--border)'}`, '&:hover': { bgcolor: on ? color : 'var(--accent-soft)' } }} />
        );
      })}
    </Box>
  );
};

export default TechTypeChips;
