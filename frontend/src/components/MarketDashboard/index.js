// Dashboard tab (the app's first page): charts of all the companies saved on the Competitors tab.
//   1. Company sizes (donut)   2. Most common services   3. Most used technologies   4. Industries served
//   5. Technology trends (line): week by week from saved history, or by founding period until there is history
// Same-meaning names ("SEO", "SEO Services", "Search Engine Optimization") are merged by the
// backend (AI, decided once per name). Filters: city, size, and a hand-picked list of companies.
import React, { useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import {
  Alert, Autocomplete, Box, Button, Checkbox, Chip, CircularProgress, Dialog, DialogContent, DialogTitle, FormControl, Grid,
  IconButton, InputAdornment, InputLabel, ListItemText, MenuItem, OutlinedInput, Paper, Select, TextField, Typography, useTheme
} from '@mui/material';
import {
  FilterAltOff as ClearIcon, AutoAwesome as AutoAwesomeIcon, Business as BusinessIcon, LocationOn as LocationIcon,
  SettingsApplications as ServiceIcon, Code as CodeIcon, Close as CloseIcon, Search as SearchIcon
} from '@mui/icons-material';
import { SIZE_ORDER, sizeColor } from '../../utils/sizeColors';
import {
  Bar, BarChart, CartesianGrid, Cell, LabelList, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis
} from 'recharts';

const API_URL = 'http://localhost:8000/api';

// Colors: each bar chart has its own single hue (services purple, technologies teal,
// industries amber); the size donut uses the size colours shared with the size badges.
// Text always uses the text colours. Dark mode uses deeper steps (checked for contrast).
const CHART_COLOR = {
  light: { services: '#6366f1', technologies: '#14b8a6', industries: '#f59e0b' },
  dark: { services: '#6366f1', technologies: '#0d9488', industries: '#d97706' },
};
// Plain values for chart parts drawn as SVG attributes (CSS variables don't work there)
const INK = {
  light: { text: '#0f172a', text2: '#64748b', grid: '#eeecf6', surface: '#ffffff' },
  dark: { text: '#eceaf7', text2: '#8d8aa8', grid: '#2c2a47', surface: '#17162a' },
};
const TEXT = 'var(--text)';
const TEXT_2 = 'var(--text-3)';
const TOP_N = 10;

// Technology trend: 5 lines, fixed colour order (checked for colour-blind safety in both modes)
const TREND_COLORS = {
  light: ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac'],
  dark: ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b'],
};
const TREND_TOP = 5;
const ERAS = [
  { label: 'Before 2010', test: y => y < 2010 },
  { label: '2010-2017', test: y => y >= 2010 && y <= 2017 },
  { label: '2018 and later', test: y => y >= 2018 },
];

// Technology types (sorted by AI on the backend); chip labels for the filters
const TECH_TYPES = [
  ['Tech area', 'Tech areas'],
  ['Language & framework', 'Languages & frameworks'],
  ['Platform & service', 'Platforms'],
  ['Software tool', 'Tools'],
  ['Hardware', 'Hardware'],
  ['Other', 'Not sorted yet'],
];

// Filter chips: All + each type that has at least one item (with its count)
const TypeChips = ({ items, types, value, onChange, color }) => {
  const counts = {};
  items.forEach(i => { const t = types[i.name] || 'Other'; counts[t] = (counts[t] || 0) + 1; });
  const options = [['All', 'All', items.length], ...TECH_TYPES.filter(([k]) => counts[k]).map(([k, l]) => [k, l, counts[k]])];
  return (
    <Box sx={{ display: 'flex', gap: 0.75, flexWrap: 'wrap', mb: 2 }}>
      {options.map(([key, label, n]) => {
        const on = value === key;
        return (
          <Chip key={key} size="small" clickable onClick={() => onChange(key)} label={`${label} (${n})`}
            sx={{ fontWeight: 600, bgcolor: on ? color : 'var(--surface-2)', color: on ? '#fff' : TEXT,
              border: `1px solid ${on ? color : 'var(--border)'}`, '&:hover': { bgcolor: on ? color : 'var(--accent-soft)' } }} />
        );
      })}
    </Box>
  );
};

const byType = (items, types, type) => (type === 'All' ? items : items.filter(i => (types[i.name] || 'Other') === type));

const card = { p: 3, borderRadius: 3, border: '1px solid var(--border)', bgcolor: 'var(--surface)', height: '100%' };

// Count how many companies have each group; keep which companies, for the tooltip
const countBy = (companies, kind) => {
  const map = new Map();
  companies.forEach(c => (c[kind] || []).forEach(g => {
    if (!map.has(g)) map.set(g, []);
    map.get(g).push(c.name);
  }));
  return [...map.entries()]
    .map(([name, who]) => ({ name, count: who.length, who }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
};

const TooltipBox = ({ active, payload }) => {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  const who = d.who || [];
  return (
    <Paper elevation={3} sx={{ p: 1.5, borderRadius: 2, maxWidth: 280 }}>
      <Typography variant="body2" sx={{ fontWeight: 700, color: TEXT }}>{d.name}</Typography>
      <Typography variant="caption" sx={{ color: TEXT_2 }}>
        {d.count} {d.count === 1 ? 'company' : 'companies'}
      </Typography>
      <Typography variant="body2" sx={{ mt: 0.5, color: TEXT }}>
        {who.slice(0, 8).join(', ')}{who.length > 8 ? ` +${who.length - 8} more` : ''}
      </Typography>
    </Paper>
  );
};

const ChartCard = ({ title, subtitle, children }) => (
  <Paper elevation={0} sx={card}>
    <Typography variant="subtitle1" sx={{ fontWeight: 700, color: TEXT }}>{title}</Typography>
    <Typography variant="caption" sx={{ color: TEXT_2, display: 'block', mb: 2 }}>{subtitle}</Typography>
    {children}
  </Paper>
);

const Empty = () => (
  <Box sx={{ py: 6, textAlign: 'center' }}>
    <Typography variant="body2" color="text.secondary">No data for the selected companies</Typography>
  </Box>
);

// Horizontal bars: names are long, so they go on the left
const TopBars = ({ data, color }) => {
  const mode = useTheme().palette.mode;
  const ink = INK[mode];
  if (!data.length) return <Empty />;
  const rows = data.slice(0, TOP_N);
  return (
    <ResponsiveContainer width="100%" height={rows.length * 34 + 30}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 32, bottom: 0, left: 0 }} barCategoryGap={6}>
        <CartesianGrid horizontal={false} stroke={ink.grid} />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: ink.text2 }} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey="name" width={170} tick={{ fontSize: 12, fill: ink.text }} axisLine={false} tickLine={false}
          tickFormatter={(v) => (v.length > 24 ? `${v.slice(0, 23)}…` : v)} />
        <Tooltip content={<TooltipBox />} cursor={{ fill: mode === 'dark' ? 'rgba(255,255,255,0.05)' : 'rgba(15,23,42,0.04)' }} />
        <Bar dataKey="count" fill={color} radius={[0, 4, 4, 0]} maxBarSize={22}>
          <LabelList dataKey="count" position="right" style={{ fontSize: 12, fill: ink.text, fontWeight: 600 }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
};

// Monday of the week a "YYYY-MM-DD" date falls in
const weekOf = (iso) => {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d;
};
const shortDate = (d) => d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });

// Rows for the chart: one per week (real history) or, until there are 2+ weeks, one per founding period
const trendRows = (companies, techs) => {
  const weeks = [...new Set(companies.flatMap(c => (c.history || []).map(h => weekOf(h.date).getTime())))].sort();
  if (weeks.length >= 2) {
    const rows = weeks.map(start => {
      const end = start + 7 * 86400000;
      // each company's latest snapshot up to the end of this week
      const latest = companies.map(c => [...(c.history || [])].reverse()
        .find(h => new Date(`${h.date}T00:00:00`).getTime() < end)).filter(Boolean);
      const row = { label: shortDate(new Date(start)), total: latest.length };
      techs.forEach(t => {
        const n = latest.filter(h => h.technologies.includes(t)).length;
        row[t] = latest.length ? Math.round((n / latest.length) * 100) : 0;
        row[`${t}__n`] = n;
      });
      return row;
    });
    return { mode: 'weeks', rows };
  }
  const rows = ERAS.map(era => {
    const group = companies.filter(c => c.founded_year && era.test(c.founded_year));
    const row = { label: era.label, total: group.length };
    techs.forEach(t => {
      const n = group.filter(c => (c.technologies || []).includes(t)).length;
      row[t] = group.length ? Math.round((n / group.length) * 100) : 0;
      row[`${t}__n`] = n;
    });
    return row;
  }).filter(r => r.total > 0);
  return { mode: 'eras', rows };
};

const TrendTooltip = ({ active, payload, label, mode: viewMode }) => {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <Paper elevation={3} sx={{ p: 1.5, borderRadius: 2, minWidth: 220 }}>
      <Typography variant="body2" sx={{ fontWeight: 700, color: TEXT }}>
        {viewMode === 'weeks' ? `Week of ${label}` : `Founded ${label}`}
      </Typography>
      <Typography variant="caption" sx={{ color: TEXT_2 }}>{row.total} {row.total === 1 ? 'company' : 'companies'}</Typography>
      {[...payload].sort((a, b) => b.value - a.value).map(p => (
        <Box key={p.dataKey} sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 0.5 }}>
          <Box sx={{ width: 10, height: 10, borderRadius: '50%', bgcolor: p.color, flexShrink: 0 }} />
          <Typography variant="body2" sx={{ color: TEXT, flex: 1 }}>{p.dataKey}</Typography>
          <Typography variant="body2" sx={{ color: TEXT, fontWeight: 700 }}>{p.value}%</Typography>
          <Typography variant="caption" sx={{ color: TEXT_2 }}>({row[`${p.dataKey}__n`]})</Typography>
        </Box>
      ))}
    </Paper>
  );
};

// Top technologies over time. Colours follow the technology (its rank across ALL companies),
// so a filter never repaints a line.
const TechTrend = ({ companies, allCompanies }) => {
  const mode = useTheme().palette.mode;
  const ink = INK[mode];
  const techs = countBy(companies, 'technologies').slice(0, TREND_TOP).map(t => t.name);
  const globalRank = countBy(allCompanies, 'technologies').map(t => t.name);
  const colorOf = {};
  const used = new Set();
  techs.forEach(t => { const i = globalRank.indexOf(t); if (i > -1 && i < TREND_TOP) { colorOf[t] = i; used.add(i); } });
  techs.forEach(t => {
    if (colorOf[t] === undefined) { const free = [0, 1, 2, 3, 4].find(i => !used.has(i)); colorOf[t] = free; used.add(free); }
  });
  const palette = TREND_COLORS[mode];

  if (!techs.length) return <Empty />;
  const { mode: viewMode, rows } = trendRows(companies, techs);
  if (rows.length < 2) {
    return (
      <Box sx={{ py: 5, textAlign: 'center' }}>
        <Typography variant="body2" color="text.secondary">
          Not enough data for a line yet. It needs companies founded in at least 2 different periods
          ({ERAS.map(e => e.label).join(', ')}), or companies analyzed again in a later week.
        </Typography>
      </Box>
    );
  }
  // Legend value: latest week (weeks view) or share of all companies shown (founding-period view)
  const last = rows[rows.length - 1];
  const legendValue = (t) => (viewMode === 'weeks'
    ? last[t]
    : Math.round((companies.filter(c => (c.technologies || []).includes(t)).length / companies.length) * 100));

  return (
    <Box>
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={rows} margin={{ top: 10, right: 24, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={ink.grid} />
          <XAxis dataKey="label" tick={{ fontSize: 12, fill: ink.text }} axisLine={{ stroke: ink.grid }} tickLine={false} padding={{ left: 24, right: 24 }} />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={v => `${v}%`} width={44}
            tick={{ fontSize: 11, fill: ink.text2 }} axisLine={false} tickLine={false} />
          <Tooltip content={<TrendTooltip mode={viewMode} />} cursor={{ stroke: ink.text2, strokeDasharray: '3 3' }} />
          {techs.map(t => (
            <Line key={t} type="linear" dataKey={t} stroke={palette[colorOf[t]]} strokeWidth={2}
              dot={{ r: 4, strokeWidth: 2, stroke: ink.surface, fill: palette[colorOf[t]] }}
              activeDot={{ r: 6, strokeWidth: 2, stroke: ink.surface }} isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
      {/* Legend with the latest value as text, so no line is read by colour alone */}
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 2, mt: 1.5, justifyContent: 'center' }}>
        {techs.map(t => (
          <Box key={t} sx={{ display: 'flex', alignItems: 'center', gap: 0.75 }}>
            <Box sx={{ width: 14, height: 3, borderRadius: 2, bgcolor: palette[colorOf[t]] }} />
            <Typography variant="body2" sx={{ color: TEXT }}>{t}</Typography>
            <Typography variant="body2" sx={{ color: TEXT, fontWeight: 700 }}>{legendValue(t)}%</Typography>
          </Box>
        ))}
      </Box>
      <Typography variant="caption" sx={{ color: TEXT_2, display: 'block', textAlign: 'center', mt: 1 }}>
        {viewMode === 'weeks'
          ? `% of competitors using each technology, week by week. Legend shows the latest week (${last.label}).`
          : '% of companies founded in each period that use each technology (older vs newer companies). '
            + 'Legend shows the share of all companies shown. This becomes a week-by-week trend once companies are analyzed again in a later week.'}
      </Typography>
    </Box>
  );
};

const SizeDonut = ({ companies }) => {
  const mode = useTheme().palette.mode;
  const data = SIZE_ORDER.map(size => {
    const who = companies.filter(c => c.size === size).map(c => c.name);
    return { name: size, count: who.length, who };
  }).filter(d => d.count > 0);
  if (!data.length) return <Empty />;
  const total = data.reduce((s, d) => s + d.count, 0);

  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 3, flexWrap: 'wrap', justifyContent: 'center' }}>
      <Box sx={{ width: 220, height: 220, position: 'relative' }}>
        <ResponsiveContainer>
          <PieChart>
            <Pie data={data} dataKey="count" nameKey="name" innerRadius={62} outerRadius={100}
              stroke={INK[mode].surface} strokeWidth={2} startAngle={90} endAngle={-270} isAnimationActive={false}>
              {data.map(d => <Cell key={d.name} fill={sizeColor(d.name, mode)} />)}
            </Pie>
            <Tooltip content={<TooltipBox />} />
          </PieChart>
        </ResponsiveContainer>
        <Box sx={{ position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', pointerEvents: 'none' }}>
          <Typography variant="h4" sx={{ fontWeight: 800, color: TEXT, lineHeight: 1 }}>{total}</Typography>
          <Typography variant="caption" sx={{ color: TEXT_2 }}>companies</Typography>
        </Box>
      </Box>
      {/* Legend with counts, so the size is never shown by color alone */}
      <Box>
        {data.map(d => (
          <Box key={d.name} sx={{ display: 'flex', alignItems: 'center', gap: 1.25, mb: 1 }}>
            <Box sx={{ width: 12, height: 12, borderRadius: '3px', bgcolor: sizeColor(d.name, mode) }} />
            <Typography variant="body2" sx={{ color: TEXT, minWidth: 130 }}>{d.name}</Typography>
            <Typography variant="body2" sx={{ color: TEXT, fontWeight: 700 }}>{d.count}</Typography>
            <Typography variant="caption" sx={{ color: TEXT_2 }}>({Math.round((d.count / total) * 100)}%)</Typography>
          </Box>
        ))}
        <Typography variant="caption" sx={{ color: TEXT_2 }}>
          Startup = under 50 people · Small = 50–199 · Medium = 200–999 · Enterprise = 1000+
        </Typography>
      </Box>
    </Box>
  );
};

// Colourful number tiles at the top; clicking one opens its list (or the Competitors tab)
const StatTile = ({ icon, label, value, color, onClick }) => (
  <Paper
    elevation={0} role="button" tabIndex={0} onClick={onClick}
    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick(); } }}
    sx={{ ...card, p: 2.5, display: 'flex', alignItems: 'center', gap: 2, position: 'relative', overflow: 'hidden',
      cursor: 'pointer', transition: 'transform 0.15s, box-shadow 0.15s',
      '&:hover': { transform: 'translateY(-2px)', boxShadow: '0 6px 18px rgba(15,23,42,0.08)' },
      '&:focus-visible': { outline: `2px solid ${color}`, outlineOffset: 2 } }}>
    <Box sx={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 4, bgcolor: color }} />
    <Box sx={{ width: 48, height: 48, borderRadius: 2.5, display: 'flex', alignItems: 'center', justifyContent: 'center',
      bgcolor: `${color}1f`, color }}>
      {icon}
    </Box>
    <Box>
      <Typography variant="h4" sx={{ fontWeight: 800, color: TEXT, lineHeight: 1.1 }}>{value}</Typography>
      <Typography variant="body2" sx={{ color: TEXT_2, fontWeight: 600 }}>{label}</Typography>
    </Box>
  </Paper>
);

// Popup behind a stat tile: every item with how many companies have it, and which ones
const ListPopup = ({ open, onClose, title, items, color, searchable, types }) => {
  const [q, setQ] = useState('');
  const [type, setType] = useState('All');
  useEffect(() => { if (open) { setQ(''); setType('All'); } }, [open]);
  const term = q.trim().toLowerCase();
  const typed = types ? byType(items, types, type) : items;
  const rows = term ? typed.filter(i => i.name.toLowerCase().includes(term)) : typed;
  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm" scroll="paper"
      slotProps={{ paper: { sx: { borderRadius: 3, bgcolor: 'var(--surface)' } } }}>
      <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1, pr: 1, fontWeight: 700, color: TEXT }}>
        {title}
        <Chip size="small" label={items.length} sx={{ bgcolor: `${color}1f`, color, fontWeight: 700 }} />
        <IconButton onClick={onClose} aria-label="Close" sx={{ ml: 'auto' }}><CloseIcon /></IconButton>
      </DialogTitle>
      {searchable && (
        <Box sx={{ px: 3, pb: 1.5 }}>
          <TextField
            size="small" fullWidth autoFocus placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)}
            slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }}
          />
        </Box>
      )}
      {types && (
        <Box sx={{ px: 3, mb: -0.5 }}>
          <TypeChips items={items} types={types} value={type} onChange={setType} color={color} />
        </Box>
      )}
      <DialogContent dividers sx={{ p: 0 }}>
        {rows.length === 0 ? (
          <Typography variant="body2" sx={{ color: TEXT_2, p: 3, textAlign: 'center' }}>
            {term ? `Nothing matches “${q}”.` : 'Nothing of this type.'}
          </Typography>
        ) : rows.map(r => (
          <Box key={r.name} sx={{ px: 3, py: 1.5, borderBottom: '1px solid var(--border)', '&:last-of-type': { borderBottom: 0 } }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
              <Typography variant="body2" sx={{ fontWeight: 700, color: TEXT, flex: 1 }}>
                {r.name}
                {types && (
                  <Typography component="span" variant="caption"
                    sx={{ ml: 1, px: 0.75, py: 0.25, borderRadius: 1, bgcolor: 'var(--surface-2)', border: '1px solid var(--border)', color: TEXT_2, fontWeight: 600 }}>
                    {(TECH_TYPES.find(([k]) => k === (types[r.name] || 'Other')) || [])[1]}
                  </Typography>
                )}
              </Typography>
              <Typography variant="caption" sx={{ color, fontWeight: 700, whiteSpace: 'nowrap' }}>
                {r.count} {r.count === 1 ? 'company' : 'companies'}
              </Typography>
            </Box>
            <Typography variant="caption" sx={{ color: TEXT_2 }}>{r.who.join(', ')}</Typography>
          </Box>
        ))}
      </DialogContent>
    </Dialog>
  );
};

const MultiSelect = ({ label, options, value, onChange }) => (
  <FormControl size="small" sx={{ minWidth: 180 }}>
    <InputLabel>{label}</InputLabel>
    <Select
      multiple
      value={value}
      onChange={(e) => onChange(e.target.value)}
      input={<OutlinedInput label={label} />}
      renderValue={(sel) => (sel.length === 1 ? sel[0] : `${sel.length} selected`)}
    >
      {options.map(o => (
        <MenuItem key={o} value={o} dense>
          <Checkbox size="small" checked={value.includes(o)} />
          <ListItemText primary={o} />
        </MenuItem>
      ))}
    </Select>
  </FormControl>
);

const MarketDashboard = ({ onOpenCompetitors }) => {
  const [data, setData] = useState(null);
  const [popup, setPopup] = useState(null);     // 'locations' | 'services' | 'technologies'
  const [techType, setTechType] = useState('All'); // filter on the technologies chart
  const [error, setError] = useState(null);
  const [cities, setCities] = useState([]);
  const [sizes, setSizes] = useState([]);
  const [picked, setPicked] = useState([]);    // hand-picked companies

  useEffect(() => {
    axios.get(`${API_URL}/dashboard`)
      .then(res => setData(res.data))
      .catch(e => setError(e.response?.data?.detail || e.message));
  }, []);

  const all = useMemo(() => data?.companies || [], [data]);
  const cityOptions = useMemo(() => [...new Set(all.map(c => c.city).filter(Boolean))].sort(), [all]);
  const sizeOptions = useMemo(() => SIZE_ORDER.filter(s => all.some(c => c.size === s)), [all]);

  const shown = useMemo(() => all.filter(c =>
    (!cities.length || cities.includes(c.city)) &&
    (!sizes.length || sizes.includes(c.size)) &&
    (!picked.length || picked.some(p => p.id === c.id))
  ), [all, cities, sizes, picked]);

  // Companies picked by hand that the City / Size filters leave out, with the reason
  const hiddenPicks = useMemo(() => picked.filter(p => !shown.some(c => c.id === p.id)).map(p => {
    const reasons = [];
    if (cities.length && !cities.includes(p.city)) {
      reasons.push(p.city ? `is in ${p.city}, not ${cities.join(' / ')}` : 'has no location saved');
    }
    if (sizes.length && !sizes.includes(p.size)) {
      reasons.push(p.size && p.size !== 'Unknown' ? `is ${p.size} size, not ${sizes.join(' / ')}` : 'has no company size saved');
    }
    return { name: p.name, reasons };
  }).filter(p => p.reasons.length), [picked, shown, cities, sizes]);

  const services = useMemo(() => countBy(shown, 'services'), [shown]);
  const technologies = useMemo(() => countBy(shown, 'technologies'), [shown]);
  const techTypes = useMemo(() => data?.tech_types || {}, [data]);
  const techShown = useMemo(() => byType(technologies, techTypes, techType), [technologies, techTypes, techType]);
  // The picked type has nothing left after the filters changed: go back to All
  useEffect(() => {
    if (techType !== 'All' && !techShown.length) setTechType('All');
  }, [techType, techShown.length]);
  const industries = useMemo(() => countBy(shown, 'industries'), [shown]);
  const locations = useMemo(() => countBy(shown.map(c => ({ name: c.name, cities: c.city ? [c.city] : [] })), 'cities'), [shown]);
  const filtered = cities.length || sizes.length || picked.length;
  const mode = useTheme().palette.mode;
  const colors = CHART_COLOR[mode];
  const tileColors = {
    locations: mode === 'dark' ? '#0d9488' : '#14b8a6',
    services: mode === 'dark' ? '#d97706' : '#f59e0b',
    technologies: '#e11d48',
  };
  const shownCities = locations.length;
  // Competitors tile: open that tab limited to the companies shown here (all of them = no limit)
  const openCompetitors = () => onOpenCompetitors?.(shown.length === all.length ? null : shown.map(c => c.id));
  const now = new Date();
  const weekday = now.toLocaleDateString('en-IN', { weekday: 'long' });
  const monthYear = now.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' });

  if (error) return <Alert severity="error" sx={{ borderRadius: 3 }}>{error}</Alert>;
  if (!data) return (
    <Box sx={{ textAlign: 'center', py: 8 }}>
      <CircularProgress />
      <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>Preparing charts… (new names are grouped by AI the first time)</Typography>
    </Box>
  );
  if (!all.length) return (
    <Paper elevation={0} sx={{ ...card, textAlign: 'center', py: 6 }}>
      <Typography variant="h6" sx={{ fontWeight: 700 }}>No companies yet</Typography>
      <Typography variant="body2" color="text.secondary">Analyze some companies on the Competitors tab and their charts will appear here.</Typography>
    </Paper>
  );

  return (
    <Box>
      {/* Welcome banner */}
      <Paper elevation={0} sx={{
        p: { xs: 3, md: 4 }, mb: 3, borderRadius: 4, color: 'white', position: 'relative', overflow: 'hidden',
        background: 'linear-gradient(120deg, #4f46e5 0%, #7c3aed 55%, #0d9488 100%)'
      }}>
        <Box sx={{ position: 'absolute', right: -40, top: -40, width: 200, height: 200, borderRadius: '50%', bgcolor: 'rgba(255,255,255,0.08)' }} />
        <Box sx={{ position: 'absolute', right: 80, bottom: -70, width: 160, height: 160, borderRadius: '50%', bgcolor: 'rgba(255,255,255,0.06)' }} />
        <Box sx={{ position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 2, flexWrap: 'wrap' }}>
          <Typography variant="h4" sx={{ fontWeight: 800 }}>Your market at a glance</Typography>
          {/* Today's date as a small calendar card */}
          <Box sx={{
            display: 'flex', alignItems: 'center', gap: 1.5, px: 2, py: 1.25, borderRadius: 3,
            bgcolor: 'rgba(255,255,255,0.16)', border: '1px solid rgba(255,255,255,0.28)', backdropFilter: 'blur(4px)'
          }}>
            <Typography sx={{ fontSize: 40, fontWeight: 800, lineHeight: 1 }}>{now.getDate()}</Typography>
            <Box>
              <Typography sx={{ fontSize: 16, fontWeight: 700, lineHeight: 1.2 }}>{weekday}</Typography>
              <Typography sx={{ fontSize: 14, fontWeight: 500, opacity: 0.9, lineHeight: 1.3 }}>{monthYear}</Typography>
            </Box>
          </Box>
        </Box>
      </Paper>

      {/* Stat tiles (follow the filters) */}
      <Grid container spacing={2} sx={{ mb: 3 }}>
        <Grid size={{ xs: 6, md: 3 }}><StatTile icon={<BusinessIcon />} label="Competitors" value={shown.length} color="#6366f1" onClick={openCompetitors} /></Grid>
        <Grid size={{ xs: 6, md: 3 }}><StatTile icon={<LocationIcon />} label="Locations" value={shownCities} color={tileColors.locations} onClick={() => setPopup('locations')} /></Grid>
        <Grid size={{ xs: 6, md: 3 }}><StatTile icon={<ServiceIcon />} label="Different services" value={services.length} color={tileColors.services} onClick={() => setPopup('services')} /></Grid>
        <Grid size={{ xs: 6, md: 3 }}><StatTile icon={<CodeIcon />} label="Technologies & tools" value={technologies.length} color={tileColors.technologies} onClick={() => setPopup('technologies')} /></Grid>
      </Grid>

      <ListPopup open={popup === 'locations'} onClose={() => setPopup(null)} title="Locations" items={locations} color={tileColors.locations} />
      <ListPopup open={popup === 'services'} onClose={() => setPopup(null)} title="Services" items={services} color={tileColors.services} searchable />
      <ListPopup open={popup === 'technologies'} onClose={() => setPopup(null)} title="Technologies & tools" items={technologies} color={tileColors.technologies} searchable types={techTypes} />

      {/* Filters: one row above the charts */}
      <Paper elevation={0} sx={{ ...card, height: 'auto', p: 2, mb: 3 }}>
        <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap', alignItems: 'center' }}>
          <MultiSelect label="Location" options={cityOptions} value={cities} onChange={setCities} />
          <MultiSelect label="Company size" options={sizeOptions} value={sizes} onChange={setSizes} />
          <Autocomplete
            multiple size="small" disableCloseOnSelect
            options={all} value={picked} onChange={(_, v) => setPicked(v)}
            getOptionLabel={(o) => o.name}
            isOptionEqualToValue={(a, b) => a.id === b.id}
            renderInput={(params) => <TextField {...params} label="Companies" placeholder={picked.length ? '' : 'All companies'} />}
            sx={{ minWidth: 260, flex: 1 }}
          />
          {filtered ? (
            <Button size="small" startIcon={<ClearIcon />} onClick={() => { setCities([]); setSizes([]); setPicked([]); }}
              sx={{ textTransform: 'none', fontWeight: 600 }}>
              Clear filters
            </Button>
          ) : null}
        </Box>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: 'wrap', mt: 1.5 }}>
          <Typography variant="body2" sx={{ color: TEXT_2 }}>
            Based on <b style={{ color: TEXT }}>{shown.length}</b> of {all.length} analyzed companies
          </Typography>
          {data.grouped_by_ai && (
            <Chip size="small" icon={<AutoAwesomeIcon sx={{ fontSize: 14 }} />} label="Similar names merged by AI"
              sx={{ bgcolor: 'var(--accent-soft)', color: '#6366f1', fontWeight: 600 }} />
          )}
        </Box>
      </Paper>

      {/* Picked companies hidden by the City / Size filters: say why and how to fix it */}
      {hiddenPicks.length > 0 && (
        <Alert
          severity="warning" sx={{ mb: 3, borderRadius: 3 }}
          action={(
            <Button color="inherit" size="small" onClick={() => { setCities([]); setSizes([]); }} sx={{ textTransform: 'none', fontWeight: 600 }}>
              Clear location & size
            </Button>
          )}
        >
          {hiddenPicks.map(({ name, reasons }) => (
            <div key={name}><b>{name}</b> {reasons.join(' and ')}, so it is not in the charts.</div>
          ))}
          <div>Choose the right location or company size, or clear those filters.</div>
        </Alert>
      )}

      {shown.length === 0 && hiddenPicks.length === 0 && (
        <Alert severity="info" sx={{ mb: 3, borderRadius: 3 }}>
          No analyzed company matches these filters. Choose a different location or company size, or analyze companies there on the Competitors tab.
        </Alert>
      )}

      {shown.length > 0 && shown.length < 3 && (
        <Alert severity="info" sx={{ mb: 3, borderRadius: 3 }}>
          Charts are more meaningful with at least 3 companies. Analyze more on the Competitors tab.
        </Alert>
      )}

      <Grid container spacing={3}>
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartCard title="Company sizes" subtitle="Is this market mostly small players or big ones?">
            <SizeDonut companies={shown} />
          </ChartCard>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartCard title="Industries served" subtitle="Which industries companies target (and which are left open)">
            <TopBars data={industries} color={colors.industries} />
          </ChartCard>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartCard title="Most common services" subtitle={`Top ${TOP_N}: what's standard in this market`}>
            <TopBars data={services} color={colors.services} />
          </ChartCard>
        </Grid>
        <Grid size={{ xs: 12, md: 6 }}>
          <ChartCard title="Most used technologies & tools" subtitle={`Top ${TOP_N} ${techType === 'All' ? 'of every type' : (TECH_TYPES.find(([k]) => k === techType) || [])[1]?.toLowerCase()}`}>
            <TypeChips items={technologies} types={techTypes} value={techType} onChange={setTechType} color={colors.technologies} />
            <TopBars data={techShown} color={colors.technologies} />
          </ChartCard>
        </Grid>
        <Grid size={{ xs: 12 }}>
          <ChartCard title="Technology trends" subtitle={`How the top ${TREND_TOP} technologies are spreading`}>
            <TechTrend companies={shown} allCompanies={all} />
          </ChartCard>
        </Grid>
      </Grid>
    </Box>
  );
};

export default MarketDashboard;
