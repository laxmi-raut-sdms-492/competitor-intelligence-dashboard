import React, { useState } from 'react';
import {
  Box, Paper, Typography, TextField, Button, Chip,
  Grid, Card, CardContent,
  Alert, CircularProgress, LinearProgress, Divider, Avatar, Container,
  Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  Badge, Fade, Grow, Zoom, Slide,
  useTheme, alpha, Collapse, Snackbar, Tooltip, Menu, MenuItem, ListItemIcon, ListItemText
} from '@mui/material';
import {
  Compare as CompareIcon,
  TrendingUp as TrendingUpIcon,
  CheckCircle as CheckCircleIcon,
  Cancel as CancelIcon,
  Warning as WarningIcon,
  Star as StarIcon,
  Whatshot as WhatshotIcon,
  Business as BusinessIcon,
  Code as CodeIcon,
  People as PeopleIcon,
  Settings as SettingsIcon,
  Assessment as AssessmentIcon,
  Download as DownloadIcon,
  Share as ShareIcon,
  Psychology as PsychologyIcon,
  CloudQueue as CloudQueueIcon,
  Security as SecurityIcon,
  Speed as SpeedIcon,
  AutoAwesome as AutoAwesomeIcon,
  ThumbUpAlt as ThumbUpAltIcon,
  TrendingDown as TrendingDownIcon,
  Lightbulb as LightbulbIcon,
  ExpandMore as ExpandMoreIcon,
  ExpandLess as ExpandLessIcon,
  PlayArrow as PlayArrowIcon,
  Refresh as RefreshIcon,
  History as HistoryIcon,
  RadioButtonUnchecked as PendingIcon
} from '@mui/icons-material';
import { downloadComparisonPdf, copySummaryToClipboard } from '../../utils/comparisonReport';

// Progress steps shown while a comparison runs (the server reports each one as it starts)
const STEPS = [
  { key: 'reading', label: 'Reading websites' },
  { key: 'comparing', label: 'Comparing services & technologies' },
  { key: 'strategy', label: 'Writing your strategy' },
];

const timeAgo = (iso) => {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? '' : 's'} ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? '' : 's'} ago`;
};

// Easy-to-read item tag: dark text, the colour only in the tint and border
const tagSx = (color) => ({
  height: 30, fontSize: 13.5, fontWeight: 500, color: 'var(--text)',
  bgcolor: alpha(color, 0.12), border: '1px solid', borderColor: alpha(color, 0.45),
});

// Half-circle dial: how closely a competitor overlaps with you (0-100)
const OverlapGauge = ({ name, score, level, summary, color }) => {
  const r = 52, cx = 64, cy = 62, sw = 12;
  const t = Math.PI * Math.max(0, Math.min(100, score)) / 100;
  const x = cx - r * Math.cos(t), y = cy - r * Math.sin(t);
  const nx = cx - (r - 18) * Math.cos(t), ny = cy - (r - 18) * Math.sin(t);
  return (
    <Tooltip title={summary || ''} arrow>
      <Box sx={{ textAlign: 'center', cursor: 'help', width: 136 }}>
        <svg width="128" height="74" viewBox="0 0 128 74" role="img" aria-label={`${name}: ${level} overlap, ${score} out of 100`}>
          <path d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`} fill="none" style={{ stroke: 'var(--border)' }} strokeWidth={sw} strokeLinecap="round" />
          {score > 0 && (
            <path d={`M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${x.toFixed(1)} ${y.toFixed(1)}`} fill="none" stroke={color} strokeWidth={sw} strokeLinecap="round" />
          )}
          <line x1={cx} y1={cy} x2={nx.toFixed(1)} y2={ny.toFixed(1)} style={{ stroke: 'var(--text)' }} strokeWidth="3" strokeLinecap="round" />
          <circle cx={cx} cy={cy} r="5" style={{ fill: 'var(--text)' }} />
        </svg>
        <Typography variant="subtitle2" sx={{ fontWeight: 800, color: 'var(--text)', lineHeight: 1.2 }}>{score}/100</Typography>
        <Typography variant="caption" sx={{ fontWeight: 700, color }}>{level} overlap</Typography>
        <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text-2)', wordBreak: 'break-word' }}>{name}</Typography>
      </Box>
    </Tooltip>
  );
};

const Comparison = () => {
  const theme = useTheme();
  const [targetUrl, setTargetUrl] = useState('');
  const [competitorUrls, setCompetitorUrls] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [activeTab, setActiveTab] = useState('overview');
  // From the AI comparison: which competitors offer each missing service
  const offeredBy = Object.fromEntries(
    (result?.comparison?.service_comparison?.missing_details || []).map(m => [m.name, m.by || []])
  );
  const [expandedServices, setExpandedServices] = useState({});
  const [openStrategy, setOpenStrategy] = useState({});   // which strategy titles are clicked open
  const [toast, setToast] = useState(null);
  const [step, setStep] = useState(null);          // {key, text}: the step running now
  const [itemMenu, setItemMenu] = useState(null);  // {anchor, item}: a Fill item clicked
  const [showMarked, setShowMarked] = useState(false);

  // Your "we already do this" / "not interested" choice on one Fill item. Saved for your website;
  // the comparison is then fetched again (from the saved copy, instant) with your choices applied.
  const markItem = async (item, choice, { quiet = false } = {}) => {
    try {
      const res = await fetch('http://localhost:8000/api/gap-feedback', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_url: targetUrl.trim(), item, choice }),
      });
      if (!res.ok) throw new Error((await res.json()).detail || `Server error (${res.status})`);
      const again = await fetch('http://localhost:8000/api/compare', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_url: targetUrl.trim(), competitor_urls: competitorUrls.split('\n').filter(u => u.trim()) }),
      });
      const data = await again.json();
      if (again.ok && !data.error) setResult(data);
      if (!quiet) {
        setToast(choice
          ? { severity: 'success', message: `"${item}" ${choice === 'have' ? 'marked as something you already do' : 'moved to Ignore'}`, undo: item }
          : { severity: 'info', message: `"${item}" is back as a suggestion` });
      }
    } catch (err) {
      setToast({ severity: 'error', message: `Could not save your choice: ${err.message}` });
    }
  };

  const handleDownload = () => {
    try {
      downloadComparisonPdf(result);
    } catch (err) {
      console.error(err);
      setToast({ severity: 'error', message: 'Could not create the PDF report' });
    }
  };

  const handleShare = async () => {
    const ok = await copySummaryToClipboard(result);
    setToast(ok
      ? { severity: 'success', message: 'Summary copied — paste it into WhatsApp, Slack or email' }
      : { severity: 'error', message: 'Could not copy the summary' });
  };

  // force = ignore a saved result and run the AI again
  const handleCompare = async (force = false) => {
    if (!targetUrl.trim()) {
      setError('Please enter your company URL');
      return;
    }

    if (!competitorUrls.trim()) {
      setError('Please enter at least one competitor URL');
      return;
    }

    setLoading(true);
    setError(null);
    setStep(null);

    try {
      const urlList = competitorUrls.split('\n').filter(u => u.trim());
      // The server sends one JSON line per step, then {"done": result}
      const response = await fetch('http://localhost:8000/api/compare/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_url: targetUrl.trim(), competitor_urls: urlList, force }),
      });
      if (!response.ok || !response.body) throw new Error(`Server error (${response.status})`);

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let data = null;
      while (!data) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop();
        for (const line of lines) {
          if (!line.trim()) continue;
          const event = JSON.parse(line);
          if (event.done) data = event.done;
          else if (event.step) setStep({ key: event.step, text: event.text, sites: event.sites });
        }
      }

      if (!data) setError('The comparison stopped before it finished. Please try again.');
      else if (data.error) setError(data.detail ? `${data.error}: ${data.detail}` : data.error);
      else setResult(data);
    } catch (err) {
      setError(err.message || 'Failed to compare companies');
    }

    setLoading(false);
  };

  const toggleServiceExpand = (category) => {
    setExpandedServices(prev => ({
      ...prev,
      [category]: !prev[category]
    }));
  };

  const getScoreColor = (score) => {
    if (score >= 80) return '#22c55e';
    if (score >= 60) return '#f59e0b';
    return '#ef4444';
  };

  const getScoreGradient = (score) => {
    if (score >= 80) return 'linear-gradient(135deg, #22c55e, #16a34a)';
    if (score >= 60) return 'linear-gradient(135deg, #f59e0b, #d97706)';
    return 'linear-gradient(135deg, #ef4444, #dc2626)';
  };

  if (loading) {
    return (
      <Box sx={{ 
        p: 4, 
        textAlign: 'center',
        minHeight: '60vh',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems: 'center'
      }}>
        <Box sx={{ position: 'relative', display: 'inline-flex' }}>
          <CircularProgress 
            size={80} 
            sx={{ 
              color: '#6366f1',
              '& .MuiCircularProgress-circle': {
                strokeLinecap: 'round',
              }
            }} 
          />
          <Box
            sx={{
              position: 'absolute',
              top: 0,
              left: 0,
              bottom: 0,
              right: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <AutoAwesomeIcon sx={{ color: '#6366f1', fontSize: 32 }} />
          </Box>
        </Box>
        <Typography variant="h5" sx={{ mt: 4, fontWeight: 700, color: 'var(--text)' }}>
          Comparing your company with competitors
        </Typography>
        <Paper elevation={0} sx={{ mt: 3, p: 2.5, width: '100%', maxWidth: 440, borderRadius: 3, border: '1px solid var(--border)', bgcolor: 'var(--surface)', textAlign: 'left' }}>
          {STEPS.map((st, i) => {
            const current = STEPS.findIndex(x => x.key === step?.key);
            const state = step?.key === 'saved' ? 'done' : i < current ? 'done' : i === current ? 'active' : 'waiting';
            return (
              <Box key={st.key} sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5, py: 1 }}>
                <Box sx={{ width: 22, display: 'flex', justifyContent: 'center', pt: 0.25 }}>
                  {state === 'done' && <CheckCircleIcon sx={{ fontSize: 22, color: '#16a34a' }} />}
                  {state === 'active' && <CircularProgress size={18} sx={{ color: '#6366f1' }} />}
                  {state === 'waiting' && <PendingIcon sx={{ fontSize: 22, color: 'var(--text-3)' }} />}
                </Box>
                <Box>
                  <Typography sx={{ fontSize: 15, fontWeight: state === 'waiting' ? 500 : 700, color: state === 'waiting' ? 'var(--text-3)' : 'var(--text)' }}>
                    {st.label}
                  </Typography>
                  {state === 'active' && step?.text && (
                    <Typography variant="body2" sx={{ color: 'var(--text-2)' }}>{step.text}…</Typography>
                  )}
                  {/* Reading: one line per website, "8 of ~17 pages" (the total is a guess until it's done) */}
                  {state === 'active' && st.key === 'reading' && step?.sites?.length > 0 && (
                    <Box sx={{ mt: 1.25, display: 'flex', flexDirection: 'column', gap: 1.25, minWidth: 300 }}>
                      {step.sites.map(site => {
                        const reading = site.stage === 'reading';
                        const pct = site.stage === 'reading'
                          ? (site.expected ? Math.min(100, (site.read / site.expected) * 100) : 0)
                          : 100;
                        const status = site.stage === 'failed' ? 'Could not read'
                          : site.stage === 'done' ? `Done · ${site.read} pages`
                          : site.stage === 'ai' ? `${site.read} pages read · reading with AI…`
                          : site.read ? `${site.read} of ~${site.expected} pages` : 'Opening…';
                        return (
                          <Box key={site.site}>
                            <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 2 }}>
                              <Typography variant="caption" sx={{ color: 'var(--text)', fontWeight: 600 }}>{site.site}</Typography>
                              <Typography variant="caption" sx={{ color: site.stage === 'failed' ? '#dc2626' : 'var(--text-2)' }}>{status}</Typography>
                            </Box>
                            <LinearProgress
                              variant={site.stage === 'ai' ? 'indeterminate' : 'determinate'} value={pct}
                              sx={{ mt: 0.5, height: 6, borderRadius: 3, bgcolor: 'var(--border)',
                                '& .MuiLinearProgress-bar': { borderRadius: 3,
                                  bgcolor: site.stage === 'failed' ? '#dc2626' : site.stage === 'done' ? '#16a34a' : '#6366f1' } }}
                            />
                            {reading && site.read > 0 && (
                              <Typography variant="caption" sx={{ color: 'var(--text-3)' }}>
                                about {Math.max(site.expected - site.read, 0)} pages remaining
                              </Typography>
                            )}
                          </Box>
                        );
                      })}
                    </Box>
                  )}
                  {state === 'done' && st.key === 'reading' && step?.key !== 'saved' && (
                    <Typography variant="body2" sx={{ color: 'var(--text-3)' }}>Done</Typography>
                  )}
                </Box>
              </Box>
            );
          })}
        </Paper>
      </Box>
    );
  }

  return (
    <Container maxWidth="xl" sx={{ py: 4 }}>
      {/* Header Section */}
      <Paper
        elevation={0}
        sx={{ 
          p: { xs: 3, md: 4 }, 
          mb: 4, 
          borderRadius: 4,
          background: 'linear-gradient(135deg, var(--surface) 0%, var(--accent-soft) 100%)',
          border: '1px solid var(--border)',
          position: 'relative',
          overflow: 'hidden'
        }}
      >
        <Box sx={{ position: 'absolute', top: -50, right: -50, opacity: 0.05 }}>
          <AssessmentIcon sx={{ fontSize: 200, color: '#6366f1' }} />
        </Box>
        <Grid container alignItems="center" justifyContent="space-between">
          <Grid size={{  }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
              <Avatar 
                sx={{ 
                  bgcolor: '#6366f1', 
                  width: 56, 
                  height: 56,
                  boxShadow: '0 8px 24px rgba(99,102,241,0.3)'
                }}
              >
                <CompareIcon sx={{ fontSize: 32 }} />
              </Avatar>
              <Box>
                <Typography variant="h4" sx={{ fontWeight: 800, color: 'var(--text)' }}>
                  Competitive Intelligence
                </Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
                  Compare your company against competitors to identify opportunities and gaps
                </Typography>
              </Box>
            </Box>
          </Grid>
          <Grid size={{  }}>
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Chip 
                label="Live Analysis" 
                size="medium"
                icon={<AutoAwesomeIcon sx={{ fontSize: 16 }} />}
                sx={{ 
                  bgcolor: 'rgba(34,197,94,0.14)', 
                  color: '#16a34a', 
                  fontWeight: 600,
                  '& .MuiChip-icon': { color: '#16a34a' }
                }}
              />
   
            </Box>
          </Grid>
        </Grid>
      </Paper>

      {/* Input Section */}
      <Paper
        elevation={0}
        sx={{ 
          p: { xs: 3, md: 4 }, 
          mb: 4, 
          borderRadius: 4,
          border: '1px solid var(--border)',
          bgcolor: 'var(--surface)',
          boxShadow: '0 4px 16px rgba(0,0,0,0.02)'
        }}
      >
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 3 }}>
          <SettingsIcon sx={{ color: '#6366f1' }} />
          <Typography variant="subtitle1" sx={{ fontWeight: 700, color: 'var(--text)' }}>
            Configure Comparison
          </Typography>
        
        </Box>
        
        <Grid container spacing={3} alignItems="flex-start">
          <Grid size={{ xs: 12, md: 5 }}>
            {/* Same 3-line height as the competitor box; still one URL (line breaks are dropped) */}
            <TextField
              fullWidth
              multiline
              rows={3}
              label="Your Company URL"
              placeholder="https://www.yourcompany.com"
              value={targetUrl}
              onChange={(e) => setTargetUrl(e.target.value.replace(/[\r\n]+/g, ''))}
              sx={{
                '& .MuiOutlinedInput-root': {
                  borderRadius: 3,
                  bgcolor: 'var(--surface-2)',
                  transition: 'all 0.2s',
                  '&:hover': { 
                    bgcolor: 'var(--surface-2)',
                    '& fieldset': { borderColor: '#6366f1' }
                  },
                  '&.Mui-focused': {
                    bgcolor: 'var(--surface)',
                    '& fieldset': { borderColor: '#6366f1', borderWidth: 2 }
                  }
                }
              }}
              InputProps={{
                startAdornment: <BusinessIcon sx={{ color: '#6366f1', mr: 1, alignSelf: 'flex-start' }} />
              }}
            />
          </Grid>
          <Grid size={{ xs: 12, md: 5 }}>
            <TextField
              fullWidth
              multiline
              rows={3}
              label="Competitor URLs"
              placeholder="https://competitor1.com&#10;https://competitor2.com&#10;https://competitor3.com"
              value={competitorUrls}
              onChange={(e) => setCompetitorUrls(e.target.value)}
              sx={{
                '& .MuiOutlinedInput-root': {
                  borderRadius: 3,
                  bgcolor: 'var(--surface-2)',
                  transition: 'all 0.2s',
                  '&:hover': { 
                    bgcolor: 'var(--surface-2)',
                    '& fieldset': { borderColor: '#6366f1' }
                  },
                  '&.Mui-focused': {
                    bgcolor: 'var(--surface)',
                    '& fieldset': { borderColor: '#6366f1', borderWidth: 2 }
                  }
                }
              }}
              InputProps={{
                startAdornment: <PeopleIcon sx={{ color: '#6366f1', mr: 1, alignSelf: 'flex-start' }} />
              }}
            />
          </Grid>
          <Grid size={{ xs: 12, md: 2 }}>
            <Button
              fullWidth
              variant="contained"
              onClick={() => handleCompare(false)}
              disabled={loading}
              sx={{
                height: 48,
                borderRadius: 3,
                background: 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)',
                boxShadow: '0 4px 16px rgba(99,102,241,0.3)',
                '&:hover': {
                  boxShadow: '0 6px 24px rgba(99,102,241,0.4)',
                  transform: 'translateY(-1px)',
                  background: 'linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%)'
                },
                transition: 'all 0.3s ease',
                px: 2,
                textTransform: 'none'
              }}
            >
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, whiteSpace: 'nowrap' }}>
                <PlayArrowIcon sx={{ fontSize: 20 }} />
                <Typography variant="body2" sx={{ fontWeight: 700, whiteSpace: 'nowrap' }}>
                  Run analysis
                </Typography>
              </Box>
            </Button>
          </Grid>
        </Grid>

        {error && (
          <Fade in={!!error}>
            <Alert 
              severity="error" 
              sx={{ 
                mt: 3, 
                borderRadius: 3,
                '& .MuiAlert-icon': { fontSize: 24 }
              }}
            >
              {error}
            </Alert>
          </Fade>
        )}
      </Paper>

      {/* Results Section */}
      {result && (
        <Box>
          {result.from_saved && (
            <Alert
              severity="info" icon={<HistoryIcon />} sx={{ mb: 3, borderRadius: 3 }}
              action={(
                <Button color="inherit" size="small" startIcon={<RefreshIcon />} onClick={() => handleCompare(true)}
                  sx={{ textTransform: 'none', fontWeight: 600 }}>
                  Run fresh analysis
                </Button>
              )}
            >
              Showing the saved result from {timeAgo(result.saved_at)}. None of these companies has been analyzed again since.
            </Alert>
          )}
          {/* You vs them: your company on the left, the competitors on the right */}
          <Paper
            elevation={0}
            sx={{
              p: { xs: 3, md: 4 }, mb: 4, borderRadius: 4, overflow: 'hidden', position: 'relative',
              background: 'linear-gradient(120deg, #4f46e5 0%, #7c3aed 48%, #0f766e 52%, #0d9488 100%)',
              color: 'white'
            }}
          >
            <Box sx={{ display: 'grid', gridTemplateColumns: { xs: '1fr', md: '1fr auto 1fr' }, gap: { xs: 2, md: 4 }, alignItems: 'center' }}>
              {/* You */}
              <Box sx={{ textAlign: { xs: 'center', md: 'left' }, minWidth: 0 }}>
                <Typography variant="caption" sx={{ fontWeight: 700, letterSpacing: 1.5, opacity: 0.85 }}>YOU</Typography>
                <Typography variant="h4" sx={{ fontWeight: 800, mt: 0.5, wordBreak: 'break-word' }}>
                  {result.target?.company || 'Your Company'}
                </Typography>
                <Typography variant="body2" sx={{ opacity: 0.85, wordBreak: 'break-all' }}>
                  {(result.target?.url || '').replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}
                </Typography>
                <Chip size="small" label={`${(result.comparison?.service_comparison?.common_services?.length || 0) +
                  (result.comparison?.service_comparison?.unique_to_target?.length || 0)} services`}
                  sx={{ mt: 1.5, bgcolor: 'rgba(255,255,255,0.18)', color: 'white', fontWeight: 600 }} />
              </Box>

              {/* VS badge */}
              <Box sx={{ display: 'flex', justifyContent: 'center' }}>
                <Avatar sx={{
                  width: 64, height: 64, bgcolor: 'white', color: '#4f46e5', fontWeight: 900, fontSize: 22,
                  boxShadow: '0 8px 24px rgba(0,0,0,0.25)', border: '3px solid rgba(255,255,255,0.6)'
                }}>
                  VS
                </Avatar>
              </Box>

              {/* Them */}
              <Box sx={{ textAlign: { xs: 'center', md: 'right' }, minWidth: 0 }}>
                <Typography variant="caption" sx={{ fontWeight: 700, letterSpacing: 1.5, opacity: 0.85 }}>
                  {(result.competitors || []).length === 1 ? 'COMPETITOR' : `${(result.competitors || []).length} COMPETITORS`}
                </Typography>
                <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, mt: 1, justifyContent: { xs: 'center', md: 'flex-end' } }}>
                  {(result.competitors || []).map((c, i) => (
                    <Box key={i} sx={{ px: 1.5, py: 0.75, borderRadius: 2, bgcolor: 'rgba(255,255,255,0.16)', border: '1px solid rgba(255,255,255,0.25)', minWidth: 0 }}>
                      <Typography variant="subtitle1" sx={{ fontWeight: 800, lineHeight: 1.2, wordBreak: 'break-word' }}>{c.company || 'Competitor'}</Typography>
                      <Typography variant="caption" sx={{ opacity: 0.85, wordBreak: 'break-all' }}>
                        {(c.url || '').replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}
                      </Typography>
                    </Box>
                  ))}
                </Box>
              </Box>
            </Box>
          </Paper>

          {/* KPI Cards */}
          <Grid container spacing={3} sx={{ mb: 4 }}>
            {[
              {
                title: 'Shared Services',
                value: result.comparison?.service_comparison?.common_services?.length || 0,
                icon: <SettingsIcon />,
                color: '#6366f1',
                bg: 'var(--accent-soft)',
                trend: 'Common ground'
              },
              {
                title: 'Your Unique Services',
                value: result.comparison?.service_comparison?.unique_to_target?.length || 0,
                icon: <StarIcon />,
                color: '#22c55e',
                bg: 'rgba(34,197,94,0.08)',
                trend: 'Competitive advantage'
              },
              {
                title: 'Missing Services',
                value: result.comparison?.service_comparison?.missing_from_target?.length || 0,
                icon: <WarningIcon />,
                color: '#ef4444',
                bg: 'rgba(239,68,68,0.08)',
                trend: 'Growth opportunity'
              }
            ].map((kpi, idx) => (
              <Grid size={{ xs: 12, sm: 4, md: 4 }} key={idx}>
                <Card 
                  sx={{ 
                    p: 3, 
                    borderRadius: 4,
                    border: '1px solid var(--border)',
                    boxShadow: '0 2px 8px rgba(0,0,0,0.02)',
                    transition: 'all 0.3s ease',
                    '&:hover': {
                      boxShadow: '0 12px 40px rgba(0,0,0,0.06)',
                      transform: 'translateY(-6px)',
                      borderColor: kpi.color
                    }
                  }}
                >
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                    <Avatar sx={{ bgcolor: kpi.bg, color: kpi.color, width: 52, height: 52 }}>
                      {kpi.icon}
                    </Avatar>
                    <Box>
                      <Typography variant="caption" color="text.secondary" sx={{ fontWeight: 500, textTransform: 'uppercase', letterSpacing: 0.5 }}>
                        {kpi.title}
                      </Typography>
                      <Typography variant="h3" sx={{ fontWeight: 800, color: 'var(--text)', lineHeight: 1.2 }}>
                        {kpi.value}
                      </Typography>
                      <Typography variant="caption" color="text.secondary" sx={{ display: 'flex', alignItems: 'center', gap: 0.5, mt: 0.5 }}>
                        <Box component="span" sx={{ color: kpi.color }}>•</Box>
                        {kpi.trend}
                      </Typography>
                    </Box>
                  </Box>
                </Card>
              </Grid>
            ))}
          </Grid>

          {/* Service Comparison Table */}
          <Paper
            elevation={0}
            sx={{ 
              p: { xs: 3, md: 4 }, 
              mb: 4, 
              borderRadius: 4,
              border: '1px solid var(--border)',
              bgcolor: 'var(--surface)'
            }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 3 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, color: 'var(--text)' }}>
                <SettingsIcon sx={{ mr: 1, color: '#6366f1', verticalAlign: 'middle' }} />
                Service Analysis
              </Typography>
              <Chip 
                label={`${(result.comparison?.service_comparison?.common_services?.length || 0) +
                        (result.comparison?.service_comparison?.unique_to_target?.length || 0)} your services`}
                size="small"
                sx={{ bgcolor: 'var(--surface-2)' }}
              />
            </Box>
            
            <TableContainer>
              <Table>
                <TableHead>
                  <TableRow sx={{ bgcolor: 'var(--surface-2)', borderRadius: 2 }}>
                    <TableCell sx={{ fontWeight: 700, color: 'var(--text)' }}>Category</TableCell>
                    <TableCell sx={{ fontWeight: 700, color: 'var(--text)' }}>Services</TableCell>
                    <TableCell sx={{ fontWeight: 700, color: 'var(--text)' }} align="center">Count</TableCell>
                    <TableCell sx={{ fontWeight: 700, color: 'var(--text)' }} align="center">Status</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {[
                    {
                      category: 'shared',
                      displayName: 'Shared Services',
                      items: result.comparison?.service_comparison?.common_services || [],
                      color: '#6366f1',
                      status: 'Common',
                      icon: <SettingsIcon sx={{ fontSize: 16 }} />
                    },
                    {
                      category: 'unique',
                      displayName: 'Your Unique Services',
                      items: result.comparison?.service_comparison?.unique_to_target || [],
                      color: '#22c55e',
                      status: 'Advantage',
                      icon: <StarIcon sx={{ fontSize: 16 }} />
                    }
                    // Missing services are shown in the competitor rows below (red = you don't have it)
                  ].map((row, idx) => {
                    const isExpanded = expandedServices[row.category] || false;
                    const displayItems = isExpanded ? row.items : row.items.slice(0, 5);
                    const hasMore = row.items.length > 5;

                    return (
                      <TableRow 
                        key={idx}
                        sx={{ 
                          '&:hover': { bgcolor: 'var(--surface-2)' },
                          transition: 'background 0.2s'
                        }}
                      >
                        <TableCell>
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                            <Box sx={{ color: row.color }}>{row.icon}</Box>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>
                              {row.displayName}
                            </Typography>
                          </Box>
                        </TableCell>
                        <TableCell>
                          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                            {displayItems.map((item, i) => (
                              <Chip 
                                key={i} 
                                label={row.category === 'missing' && offeredBy[item]?.length
                                  ? `${item} (${offeredBy[item].join(', ')})`   /* which competitors offer it */
                                  : item} 
                                sx={tagSx(row.color)}
                              />
                            ))}
                            {hasMore && (
                              <Button
                                size="small"
                                onClick={() => toggleServiceExpand(row.category)}
                                sx={{ 
                                  minWidth: 'auto',
                                  px: 1,
                                  color: '#6366f1',
                                  fontWeight: 600,
                                  fontSize: '0.85rem',
                                  textTransform: 'none'
                                }}
                              >
                                {isExpanded ? (
                                  <><ExpandLessIcon sx={{ fontSize: 16 }} /> Show less</>
                                ) : (
                                  <><ExpandMoreIcon sx={{ fontSize: 16 }} /> +{row.items.length - 5} more</>
                                )}
                              </Button>
                            )}
                            {row.items.length === 0 && (
                              <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>
                                None found
                              </Typography>
                            )}
                          </Box>
                        </TableCell>
                        <TableCell align="center">
                          <Typography variant="h6" sx={{ fontWeight: 700, color: row.color }}>
                            {row.items.length}
                          </Typography>
                        </TableCell>
                        <TableCell align="center">
                          <Chip 
                            label={row.status} 
                            size="small" 
                            sx={{ 
                              bgcolor: alpha(row.color, 0.12), 
                              color: row.color,
                              fontWeight: 700,
                              minWidth: 80
                            }} 
                          />
                        </TableCell>
                      </TableRow>
                    );
                  })}

                  {/* One row per competitor: all their services, green = you have it, red = you don't */}
                  {(result.comparison?.service_comparison?.competitor_breakdown || []).map((comp, ci) => {
                    const services = comp.services || [];
                    const missing = services.filter(s => !s.you_have).length;
                    const key = `comp-${ci}`;
                    const isExpanded = expandedServices[key] || false;
                    const sorted = [...services].sort((a, b) => a.you_have - b.you_have);   // missing first
                    const shown = isExpanded ? sorted : sorted.slice(0, 5);

                    return (
                      <TableRow key={key} sx={{ '&:hover': { bgcolor: 'var(--surface-2)' }, transition: 'background 0.2s' }}>
                        <TableCell>
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                            <Box sx={{ color: '#8b5cf6' }}><BusinessIcon sx={{ fontSize: 16 }} /></Box>
                            <Typography variant="body2" sx={{ fontWeight: 600 }}>
                              Competitor Services
                            </Typography>
                          </Box>
                          <Typography variant="caption" sx={{ display: 'block', fontWeight: 600, color: '#8b5cf6' }}>
                            {comp.name}
                          </Typography>
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 0.5 }}>
                            <Box component="span" sx={{ color: '#16a34a' }}>green</Box> = you have it,{' '}
                            <Box component="span" sx={{ color: '#ef4444' }}>red</Box> = you don't
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                            {shown.map((s, i) => {
                              const color = s.you_have ? '#16a34a' : '#ef4444';
                              return (
                                <Chip
                                  key={i}
                                  icon={s.you_have
                                    ? <CheckCircleIcon sx={{ fontSize: 16, color: `${color} !important` }} />
                                    : <CancelIcon sx={{ fontSize: 16, color: `${color} !important` }} />}
                                  label={s.name}
                                  sx={tagSx(color)}
                                />
                              );
                            })}
                            {sorted.length > 5 && (
                              <Button
                                size="small"
                                onClick={() => toggleServiceExpand(key)}
                                sx={{ minWidth: 'auto', px: 1, color: '#6366f1', fontWeight: 600, fontSize: '0.85rem', textTransform: 'none' }}
                              >
                                {isExpanded
                                  ? <><ExpandLessIcon sx={{ fontSize: 16 }} /> Show less</>
                                  : <><ExpandMoreIcon sx={{ fontSize: 16 }} /> +{sorted.length - 5} more</>}
                              </Button>
                            )}
                            {services.length === 0 && (
                              <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>
                                None found
                              </Typography>
                            )}
                          </Box>
                        </TableCell>
                        <TableCell align="center">
                          <Typography variant="h6" sx={{ fontWeight: 700, color: '#8b5cf6' }}>
                            {services.length}
                          </Typography>
                          {missing > 0 && (
                            <Typography variant="caption" sx={{ color: '#ef4444', fontWeight: 600 }}>
                              {missing} missing
                            </Typography>
                          )}
                        </TableCell>
                        <TableCell align="center">
                          <Chip
                            label="Competitor"
                            size="small"
                            sx={{ bgcolor: alpha('#8b5cf6', 0.12), color: '#8b5cf6', fontWeight: 700, minWidth: 80 }}
                          />
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </TableContainer>
          </Paper>

          {/* Technology Analysis */}
          <Paper
            elevation={0}
            sx={{ 
              p: { xs: 3, md: 4 }, 
              mb: 4, 
              borderRadius: 4,
              border: '1px solid var(--border)',
              bgcolor: 'var(--surface)'
            }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', mb: 3 }}>
              <Typography variant="h6" sx={{ fontWeight: 700, color: 'var(--text)' }}>
                <CodeIcon sx={{ mr: 1, color: '#8b5cf6', verticalAlign: 'middle' }} />
                Technology Stack Analysis
              </Typography>
              <Chip 
                label={`${(result.comparison?.technology_comparison?.common_technologies?.length || 0) +
                        (result.comparison?.technology_comparison?.unique_to_target?.length || 0) +
                        (result.comparison?.technology_comparison?.missing_from_target?.length || 0)} technologies`}
                size="small"
                sx={{ bgcolor: 'var(--surface-2)' }}
              />
            </Box>
            
            <Grid container spacing={3}>
              <Grid size={{ xs: 12, md: 4 }}>
                <Card 
                  sx={{ 
                    p: 3, 
                    borderRadius: 3, 
                    bgcolor: 'rgba(99,102,241,0.07)',
                    border: '1px solid rgba(99,102,241,0.3)',
                    height: '100%'
                  }}
                >
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                    <CheckCircleIcon sx={{ color: '#6366f1' }} />
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#6366f1' }}>
                      Common Technologies
                    </Typography>
                    <Chip 
                      label={result.comparison?.technology_comparison?.common_technologies?.length || 0}
                      size="small"
                      sx={{ ml: 'auto', bgcolor: '#6366f1', color: 'white', fontWeight: 700 }}
                    />
                  </Box>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                    {(result.comparison?.technology_comparison?.common_technologies || []).slice(0, 10).map((t, i) => (
                      <Chip 
                        key={i} 
                        label={t} 
                        sx={tagSx('#6366f1')}
                      />
                    ))}
                    {(result.comparison?.technology_comparison?.common_technologies || []).length === 0 && (
                      <Typography variant="body2" sx={{ fontStyle: 'italic', color: 'var(--text-3)' }}>No shared technologies found</Typography>
                    )}
                  </Box>
                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 2 }}>
                    Technologies shared with competitors
                  </Typography>
                </Card>
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <Card 
                  sx={{ 
                    p: 3, 
                    borderRadius: 3, 
                    bgcolor: 'rgba(239,68,68,0.08)',
                    border: '1px solid rgba(239,68,68,0.3)',
                    height: '100%'
                  }}
                >
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                    <WarningIcon sx={{ color: '#ef4444' }} />
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#dc2626' }}>
                      Missing Technologies
                    </Typography>
                    <Chip 
                      label={result.comparison?.technology_comparison?.missing_from_target?.length || 0}
                      size="small"
                      sx={{ ml: 'auto', bgcolor: '#ef4444', color: 'white', fontWeight: 700 }}
                    />
                  </Box>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                    {(result.comparison?.technology_comparison?.missing_from_target || []).slice(0, 10).map((t, i) => (
                      <Chip 
                        key={i} 
                        label={t} 
                        sx={tagSx('#ef4444')}
                      />
                    ))}
                    {(result.comparison?.technology_comparison?.missing_from_target || []).length === 0 && (
                      <Typography variant="body2" sx={{ fontStyle: 'italic', color: 'var(--text-3)' }}>None found: you already use everything they use</Typography>
                    )}
                  </Box>
                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 2 }}>
                    Technologies to consider adopting
                  </Typography>
                </Card>
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <Card 
                  sx={{ 
                    p: 3, 
                    borderRadius: 3, 
                    bgcolor: 'rgba(34,197,94,0.08)',
                    border: '1px solid rgba(34,197,94,0.3)',
                    height: '100%'
                  }}
                >
                  <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2 }}>
                    <StarIcon sx={{ color: '#16a34a' }} />
                    <Typography variant="subtitle2" sx={{ fontWeight: 700, color: '#16a34a' }}>
                      Your Unique Technologies
                    </Typography>
                    <Chip 
                      label={result.comparison?.technology_comparison?.unique_to_target?.length || 0}
                      size="small"
                      sx={{ ml: 'auto', bgcolor: '#16a34a', color: 'white', fontWeight: 700 }}
                    />
                  </Box>
                  <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
                    {(result.comparison?.technology_comparison?.unique_to_target || []).slice(0, 10).map((t, i) => (
                      <Chip 
                        key={i} 
                        label={t} 
                        sx={tagSx('#16a34a')}
                      />
                    ))}
                    {(result.comparison?.technology_comparison?.unique_to_target || []).length === 0 && (
                      <Typography variant="body2" sx={{ fontStyle: 'italic', color: 'var(--text-3)' }}>None found</Typography>
                    )}
                  </Box>
                  <Typography variant="caption" color="text.secondary" sx={{ display: 'block', mt: 2 }}>
                    Technologies exclusive to your stack
                  </Typography>
                </Card>
              </Grid>
            </Grid>
          </Paper>

          {/* Strategy (written by AI): overlap check + Fill / Defend / Ignore with next steps */}
          <Paper
            elevation={0}
            sx={{ p: { xs: 3, md: 4 }, mb: 4, borderRadius: 4, border: '1px solid var(--border)', bgcolor: 'var(--surface)' }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 3 }}>
              <LightbulbIcon sx={{ color: '#f59e0b' }} />
              <Typography variant="h6" sx={{ fontWeight: 700, color: 'var(--text)' }}>
                Strategic Recommendations
              </Typography>
              <Chip
                icon={<AutoAwesomeIcon sx={{ fontSize: 14 }} />}
                label="Written by AI"
                size="small"
                sx={{ ml: 'auto', bgcolor: 'var(--accent-soft)', color: '#6366f1', fontWeight: 600 }}
              />
            </Box>

            {!result.comparison?.strategy ? (
              <Alert severity="info" sx={{ borderRadius: 3 }}>
                AI strategy isn't available right now (no AI key, or today's AI limit is used up). Try again later.
              </Alert>
            ) : (() => {
              const strategy = result.comparison.strategy;
              const levelColor = { High: '#ef4444', Medium: '#f59e0b', Low: '#22c55e' };
              const columns = [
                { key: 'fill', title: 'Fill', subtitle: 'Gaps worth adding', color: '#e11d48', icon: <TrendingUpIcon fontSize="small" /> },
                { key: 'defend', title: 'Defend', subtitle: 'Strengths to push', color: '#16a34a', icon: <SecurityIcon fontSize="small" /> },
                { key: 'ignore', title: 'Ignore', subtitle: "Doesn't fit you", color: '#64748b', icon: <CancelIcon fontSize="small" /> },
              ];
              const toggle = (id) => setOpenStrategy(prev => ({ ...prev, [id]: !prev[id] }));

              return (
                <>
                  {/* Overlap gauges + one-line verdict */}
                  <Box sx={{ p: 2.5, mb: 3, borderRadius: 3, bgcolor: 'rgba(245,158,11,0.10)', border: '1px solid rgba(245,158,11,0.35)',
                    display: 'flex', gap: 3, alignItems: 'center', flexWrap: { xs: 'wrap', md: 'nowrap' } }}>
                    {(strategy.overlap || []).length > 0 && (
                      <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap', justifyContent: 'center', flexShrink: 0, mx: { xs: 'auto', md: 0 } }}>
                        {strategy.overlap.map((o, i) => (
                          <OverlapGauge key={i} name={o.competitor} score={o.score} level={o.level}
                            summary={o.summary} color={levelColor[o.level] || '#64748b'} />
                        ))}
                      </Box>
                    )}
                    {strategy.verdict && (
                      <Box sx={{ minWidth: 0 }}>
                        <Typography variant="caption" sx={{ fontWeight: 700, color: 'var(--amber)', letterSpacing: 1 }}>VERDICT</Typography>
                        <Typography variant="body1" sx={{ fontWeight: 600, color: 'var(--text)', lineHeight: 1.6 }}>
                          {strategy.verdict}
                        </Typography>
                        {(strategy.overlap || []).length > 0 && (
                          <Typography variant="caption" sx={{ color: 'var(--text-3)' }}>
                            Hover a dial to see why. High overlap = close rival.
                          </Typography>
                        )}
                      </Box>
                    )}
                  </Box>

                  {/* Fill | Defend | Ignore: titles only, click one to see why + next steps */}
                  <Grid container spacing={2}>
                    {columns.map(col => (
                      <Grid size={{ xs: 12, md: 4 }} key={col.key}>
                        <Box sx={{ p: 2, borderRadius: 3, height: '100%', bgcolor: alpha(col.color, 0.04), border: '1px solid', borderColor: alpha(col.color, 0.2) }}>
                          <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.75, mb: 1.5 }}>
                            <Box sx={{ color: col.color, display: 'flex' }}>{col.icon}</Box>
                            <Typography variant="subtitle1" sx={{ fontWeight: 700, color: col.color }}>{col.title}</Typography>
                            <Typography variant="caption" color="text.secondary">· {col.subtitle}</Typography>
                          </Box>

                          {(strategy[col.key] || []).length === 0 && (
                            <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>Nothing here</Typography>
                          )}

                          {(strategy[col.key] || []).map((rec, i) => {
                            const id = `${col.key}-${i}`;
                            const open = openStrategy[id] || false;
                            const count = (rec.items || []).length;
                            return (
                              <Box key={id} sx={{ mb: 1, borderRadius: 2, bgcolor: 'var(--surface)', border: '1px solid var(--border)' }}>
                                <Box
                                  onClick={() => toggle(id)}
                                  sx={{ px: 1.5, py: 1, display: 'flex', alignItems: 'center', gap: 1, cursor: 'pointer', '&:hover': { bgcolor: 'var(--surface-2)' }, borderRadius: 2 }}
                                >
                                  <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text)', flex: 1 }}>
                                    {rec.title}
                                    {col.key === 'ignore' && count > 0 && (
                                      <Box component="span" sx={{ color: 'var(--text-3)', fontWeight: 500 }}> ({count} items)</Box>
                                    )}
                                  </Typography>
                                  {open ? <ExpandLessIcon sx={{ fontSize: 18, color: 'var(--text-3)' }} /> : <ExpandMoreIcon sx={{ fontSize: 18, color: 'var(--text-3)' }} />}
                                </Box>
                                <Collapse in={open}>
                                  <Box sx={{ px: 1.5, pb: 1.5 }}>
                                    <Typography variant="body2" sx={{ color: 'var(--text-2)', lineHeight: 1.6 }}>{rec.why}</Typography>
                                    {count > 0 && (
                                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75, mt: 1 }}>
                                        {rec.items.map((item, j) => (
                                          col.key === 'fill' ? (
                                            <Tooltip key={j} title="Click: we already do this / not interested">
                                              <Chip label={item} sx={{ ...tagSx(col.color), cursor: 'pointer' }}
                                                onClick={(e) => setItemMenu({ anchor: e.currentTarget, item })} />
                                            </Tooltip>
                                          ) : <Chip key={j} label={item} sx={tagSx(col.color)} />
                                        ))}
                                      </Box>
                                    )}
                                    {col.key === 'fill' && count > 0 && (
                                      <Typography variant="caption" sx={{ display: 'block', mt: 0.75, color: 'var(--text-3)' }}>
                                        Click an item to mark it as something you already do, or not interested.
                                      </Typography>
                                    )}
                                    {(rec.steps || []).length > 0 && (
                                      <Box sx={{ mt: 1.5 }}>
                                        <Typography variant="caption" sx={{ fontWeight: 700, color: 'var(--text-3)' }}>Next steps</Typography>
                                        <Box component="ol" sx={{ m: 0, mt: 0.5, pl: 2.5 }}>
                                          {rec.steps.map((step, j) => (
                                            <Typography component="li" variant="body2" key={j} sx={{ color: 'var(--text-2)', mb: 0.5 }}>{step}</Typography>
                                          ))}
                                        </Box>
                                      </Box>
                                    )}
                                  </Box>
                                </Collapse>
                              </Box>
                            );
                          })}
                        </Box>
                      </Grid>
                    ))}
                  </Grid>

                  {/* Items you marked (for this website), with Undo */}
                  {(result.gap_feedback || []).length > 0 && (
                    <Box sx={{ mt: 2 }}>
                      <Button size="small" onClick={() => setShowMarked(v => !v)} sx={{ textTransform: 'none', color: 'var(--text-2)' }}
                        endIcon={showMarked ? <ExpandLessIcon /> : <ExpandMoreIcon />}>
                        {result.gap_feedback.length} {result.gap_feedback.length === 1 ? 'item' : 'items'} you marked
                      </Button>
                      <Collapse in={showMarked}>
                        <Box sx={{ mt: 1, display: 'flex', flexDirection: 'column', gap: 0.75 }}>
                          {result.gap_feedback.map(f => (
                            <Box key={f.item} sx={{ display: 'flex', alignItems: 'center', gap: 1.5, px: 1.5, py: 0.75, borderRadius: 2, border: '1px solid var(--border)', bgcolor: 'var(--surface)' }}>
                              <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text)', flex: 1 }}>{f.item}</Typography>
                              <Typography variant="caption" sx={{ color: 'var(--text-3)' }}>
                                {f.choice === 'have' ? 'We already do this' : 'Not interested'}
                              </Typography>
                              <Button size="small" onClick={() => markItem(f.item, null)} sx={{ textTransform: 'none' }}>Undo</Button>
                            </Box>
                          ))}
                        </Box>
                      </Collapse>
                    </Box>
                  )}
                </>
              );
            })()}
          </Paper>

          {/* Footer Action Bar */}
          <Paper
            elevation={0}
            sx={{ 
              p: 3, 
              borderRadius: 4,
              border: '1px solid var(--border)',
              bgcolor: 'var(--surface)',
              textAlign: 'center'
            }}
          >
            <Box sx={{ display: 'flex', justifyContent: 'center', gap: 2, flexWrap: 'wrap' }}>
              <Button 
                variant="outlined" 
                startIcon={<DownloadIcon />}
                onClick={handleDownload}
                sx={{ 
                  borderRadius: 3,
                  borderColor: 'var(--border)',
                  color: 'var(--text)',
                  '&:hover': { borderColor: '#6366f1', color: '#6366f1' }
                }}
              >
                Download Report
              </Button>
              <Button 
                variant="contained" 
                startIcon={<ShareIcon />}
                onClick={handleShare}
                sx={{ 
                  borderRadius: 3,
                  background: 'linear-gradient(135deg, #6366f1, #8b5cf6)',
                  '&:hover': {
                    background: 'linear-gradient(135deg, #4f46e5, #7c3aed)',
                    boxShadow: '0 8px 24px rgba(99,102,241,0.4)'
                  }
                }}
              >
                Share Results
              </Button>
            </Box>
          </Paper>
        </Box>
      )}

      <Menu anchorEl={itemMenu?.anchor} open={!!itemMenu} onClose={() => setItemMenu(null)}>
        <MenuItem onClick={() => { markItem(itemMenu.item, 'have'); setItemMenu(null); }}>
          <ListItemIcon><CheckCircleIcon fontSize="small" sx={{ color: '#16a34a' }} /></ListItemIcon>
          <ListItemText primary="We already do this" secondary="Counts as yours, not a gap" />
        </MenuItem>
        <MenuItem onClick={() => { markItem(itemMenu.item, 'skip'); setItemMenu(null); }}>
          <ListItemIcon><CancelIcon fontSize="small" sx={{ color: '#64748b' }} /></ListItemIcon>
          <ListItemText primary="Not interested" secondary="Moves to Ignore for good" />
        </MenuItem>
      </Menu>

      <Snackbar
        open={!!toast}
        autoHideDuration={toast?.undo ? 6000 : 4000}
        onClose={() => setToast(null)}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      >
        {toast ? (
          <Alert severity={toast.severity} onClose={() => setToast(null)} variant="filled"
            action={toast.undo ? (
              <Button color="inherit" size="small" onClick={() => { const item = toast.undo; setToast(null); markItem(item, null); }}>Undo</Button>
            ) : undefined}>
            {toast.message}
          </Alert>
        ) : <span />}
      </Snackbar>
    </Container>
  );
};

export default Comparison;