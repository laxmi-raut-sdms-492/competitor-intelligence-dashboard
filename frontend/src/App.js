import React, { useState, useEffect, useMemo } from 'react';
import { ThemeProvider, createTheme } from '@mui/material/styles';
import { CssBaseline, Box, Container, Typography, Paper, Grid, Card, CardContent, Chip, Button, TextField, LinearProgress, Avatar, Divider, Accordion, AccordionSummary, AccordionDetails, CircularProgress, IconButton, Badge } from '@mui/material';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, Legend, ResponsiveContainer, Cell 
} from 'recharts';
import axios from 'axios';
import CompanyDiscovery from './components/CompanyDiscovery';
import Comparison from './components/Comparison';
import Dashboard from './components/Dashboard';
import Companies from './components/Companies';
import MarketDashboard from './components/MarketDashboard';
import { getSizeLabels, getCompanySize } from './utils/companySize';
import ExpandableText from './components/common/ExpandableText';

// Icons
import { 
  Whatshot as WhatshotIcon, 
  Code as CodeIcon, 
  AccountTree as AccountTreeIcon, 
  SettingsApplications as SettingsIcon, 
  ExpandMore as ExpandMoreIcon, 
  DataUsage as DataUsageIcon, 
  Business as BusinessIcon,
  TrendingUp as TrendingUpIcon,
  Rocket as RocketIcon,
  Menu as MenuIcon,
  Dashboard as DashboardIcon,
  Search as SearchIcon,
  Notifications as NotificationsIcon,
  Person as PersonIcon,
  Compare as CompareIcon,
  DarkMode as DarkModeIcon,
  LightMode as LightModeIcon,
  Insights as InsightsIcon
} from '@mui/icons-material';

const API_URL = 'http://localhost:8000/api';

const COLORS = ['#6366f1', '#8b5cf6', '#a855f7', '#d946ef', '#ec4899', '#f43f5e', '#fb7185', '#f472b6'];

const TECH_COLORS = {
  'Python': '#3776AB', 'JavaScript': '#F7DF1E', 'React': '#61DAFB',
  'Angular': '#DD0031', 'Vue.js': '#4FC08D', 'Node.js': '#339933',
  'Django': '#092E20', 'Flask': '#000000', 'Java': '#007396',
  'AWS': '#FF9900', 'Azure': '#0078D4', 'GCP': '#4285F4',
  'Docker': '#2496ED', 'Kubernetes': '#326CE5', 'TensorFlow': '#FF6F00',
  'PyTorch': '#EE4C2C', 'MongoDB': '#47A248', 'PostgreSQL': '#336791',
  'MySQL': '#4479A1', 'Redis': '#DC382D', 'Git': '#F05032',
  'OpenAI': '#412991', 'LangChain': '#1C3C6C', 'LLM': '#7C3AED'
};

// MUI theme for light or dark mode. Page colours come from CSS variables in theme.css;
// this makes MUI's own parts (inputs, menus, tables, tooltips) match.
const makeTheme = (mode) => createTheme({
  palette: {
    mode,
    primary: { main: '#6366f1', light: '#818cf8', dark: '#4f46e5' },
    secondary: { main: '#8b5cf6', light: '#a78bfa', dark: '#7c3aed' },
    background: mode === 'dark'
      ? { default: '#0d0c18', paper: '#17162a' }
      : { default: '#f4f3fb', paper: '#ffffff' },
    text: mode === 'dark'
      ? { primary: '#eceaf7', secondary: '#b9b6d0' }
      : { primary: '#0f172a', secondary: '#475569' },
    divider: mode === 'dark' ? '#2c2a47' : '#e6e3f3',
  },
  shape: { borderRadius: 12 },
  components: {
    // Every dropdown opens just below its box and scrolls when the list is long
    MuiSelect: {
      defaultProps: {
        MenuProps: {
          anchorOrigin: { vertical: 'bottom', horizontal: 'left' },
          transformOrigin: { vertical: 'top', horizontal: 'left' },
          slotProps: { paper: { sx: { maxHeight: 320, mt: 0.5 } } },
        },
      },
    },
  },
  typography: {
    fontFamily: '"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif'
  }
});

// Light / dark: the user's choice is remembered; otherwise follow the computer's setting
const initialMode = () => {
  try {
    const saved = localStorage.getItem('themeMode');
    if (saved === 'light' || saved === 'dark') return saved;
  } catch { /* storage not available */ }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
};

function App() {
  const [urls, setUrls] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [reports, setReports] = useState([]);
  const [activeTab, setActiveTab] = useState('market');
  const [companiesVisit, setCompaniesVisit] = useState(0);   // bumped on each sidebar click, so Competitors opens on its main page
  // Opened from the Dashboard's Competitors card: { ids } (ids null = all companies); null = opened normally
  const [fromDashboard, setFromDashboard] = useState(null);
  const [mode, setMode] = useState(initialMode);
  const theme = useMemo(() => makeTheme(mode), [mode]);
  useEffect(() => { document.documentElement.dataset.theme = mode; }, [mode]);
  const toggleMode = () => {
    const next = mode === 'dark' ? 'light' : 'dark';
    setMode(next);
    try { localStorage.setItem('themeMode', next); } catch { /* fine */ }
  };
  const [error, setError] = useState(null);
  const [backendStatus, setBackendStatus] = useState('checking');
  const [expandedCompanies, setExpandedCompanies] = useState({});
  const [expandedRawData, setExpandedRawData] = useState({});
  const [techData, setTechData] = useState([]);
  const [trendingTech, setTrendingTech] = useState([]);
  const [companyCount, setCompanyCount] = useState(0);
  const [totalTech, setTotalTech] = useState(0);

  useEffect(() => {
    checkBackend();
    loadReports();
  }, []);

  useEffect(() => {
    if (result?.results?.AnalyzerAgent?.analysis) {
      const analysis = result.results.AnalyzerAgent.analysis;
      if (analysis.technology_analysis?.top_technologies) {
        const data = analysis.technology_analysis.top_technologies.map((item) => ({
          name: item.name,
          value: item.count,
          fill: TECH_COLORS[item.name] || '#6366f1'
        }));
        setTechData(data);
        setTotalTech(analysis.technology_analysis.total_technologies || 0);
        const sorted = [...data].sort((a, b) => b.value - a.value);
        setTrendingTech(sorted.slice(0, 5));
      }
      if (analysis.total_companies) setCompanyCount(analysis.total_companies);
    }
  }, [result]);

  const checkBackend = async () => {
    try {
      await axios.get('http://localhost:8000/health');
      setBackendStatus('connected');
    } catch (e) {
      setBackendStatus('disconnected');
    }
  };

  const loadReports = async () => {
    try {
      const res = await axios.get(`${API_URL}/reports`);
      setReports(res.data.reports || []);
    } catch (e) {
      console.error(e);
    }
  };

  const handleAnalyze = async () => {
    if (!urls.trim()) {
      alert('Please enter at least one URL');
      return;
    }
    setLoading(true);
    setResult(null);
    setError(null);
    try {
      const urlList = urls.split('\n').filter(u => u.trim());
      const res = await axios.post(`${API_URL}/analyze`, { urls: urlList });
      setResult(res.data);
      await loadReports();
    } catch (e) {
      setError(e.response?.data?.detail || e.message);
      alert('Error: ' + (e.response?.data?.detail || e.message));
    }
    setLoading(false);
  };

  const toggleExpand = (name) => {
    setExpandedCompanies(prev => ({ ...prev, [name]: !prev[name] }));
  };

  const toggleRawData = (name) => {
    setExpandedRawData(prev => ({ ...prev, [name]: !prev[name] }));
  };

  const getCleanedData = () => result?.results?.CleanerAgent?.cleaned_data || [];
  const getRawData = () => result?.results?.EnhancedScraperAgent?.scraped_data || [];
  const getAnalysis = () => result?.results?.AnalyzerAgent?.analysis || null;

  const cleanedData = getCleanedData();
  const rawData = getRawData();
  const analysis = getAnalysis();

  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <Box sx={{ display: 'flex', minHeight: '100vh', bgcolor: 'var(--bg)' }}>
        {/* Sidebar */}
        <Box
          sx={{
            width: 260,
            minWidth: 260,
            bgcolor: 'var(--sidebar)',           /* dark sidebar in both modes */
            height: '100vh',
            position: 'sticky',
            top: 0,
            overflow: 'auto',
            display: { xs: 'none', md: 'block' }
          }}
        >
          <Box sx={{ p: 3 }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 1.5, mb: 4 }}>
              <Avatar sx={{ width: 36, height: 36, background: 'linear-gradient(135deg, #6366f1, #14b8a6)' }}>
                <InsightsIcon fontSize="small" />
              </Avatar>
              <Box>
                <Typography variant="h6" sx={{ fontWeight: 800, fontSize: '16px', color: 'white', lineHeight: 1.2 }}>
                  Competitor Intel
                </Typography>
                <Typography variant="caption" sx={{ color: 'var(--sidebar-muted)' }}>Know your market</Typography>
              </Box>
            </Box>

            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 0.5 }}>
              {/* The old 'analyze' and 'dashboard' tabs are hidden (their code is kept below);
                  'companies' replaces both. Add them back to this list to show them again.
                  'market' is the new Dashboard (charts of the saved companies). */}
              {['market', 'companies', 'comparison'].map((tab) => (
                <motion.button
                  key={tab}
                  whileHover={{ x: 4 }}
                  whileTap={{ scale: 0.98 }}
                  onClick={() => { setActiveTab(tab); setFromDashboard(null); if (tab === 'companies') setCompaniesVisit(v => v + 1); }}
                  style={{
                    width: '100%',
                    padding: '10px 16px',
                    borderRadius: '10px',
                    border: 'none',
                    background: activeTab === tab ? 'linear-gradient(135deg, #6366f1, #8b5cf6)' : 'transparent',
                    color: activeTab === tab ? 'white' : 'var(--sidebar-text)',
                    fontWeight: 600,
                    fontSize: '14px',
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '12px',
                    transition: 'all 0.2s ease',
                    boxShadow: activeTab === tab ? '0 4px 16px rgba(99,102,241,0.45)' : 'none'
                  }}
                >
                  {tab === 'market' && <DashboardIcon />}
                  {tab === 'companies' && <BusinessIcon />}
                  {tab === 'analyze' && <SearchIcon />}
                  {tab === 'comparison' && <CompareIcon />}
                  {tab === 'dashboard' && <DashboardIcon />}
                  {tab === 'market' && 'Dashboard'}
                  {tab === 'companies' && 'Competitors'}
                  {tab === 'analyze' && 'Analyze'}
                  {tab === 'comparison' && 'Compare'}
                  {tab === 'dashboard' && 'Dashboard'}
                </motion.button>
              ))}
            </Box>

            
          </Box>
        </Box>

        {/* Main Content */}
        <Box sx={{ flex: 1, minWidth: 0 }}>
          {/* Top Navigation */}
          <Box
            sx={{
              borderBottom: '1px solid var(--border)',
              px: { xs: 2, md: 4 },
              py: 2,
              position: 'sticky',
              top: 0,
              zIndex: 1100,
              backdropFilter: 'blur(12px)',
              bgcolor: mode === 'dark' ? 'rgba(13,12,24,0.8)' : 'rgba(255,255,255,0.8)'
            }}
          >
            <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <Typography variant="h6" sx={{ fontWeight: 700, fontSize: { xs: '16px', md: '20px' } }}>
                  {activeTab === 'market' && 'Dashboard'}
                  {activeTab === 'companies' && 'Competitors'}
                  {activeTab === 'analyze' && ' Competitor Analysis'}
                  {activeTab === 'comparison' && ' Company Comparison'}
                  {activeTab === 'dashboard' && 'Intelligence Dashboard'}
                </Typography>
              </Box>
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                <IconButton onClick={toggleMode} size="small" title={mode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
                  sx={{ border: '1px solid var(--border)', color: 'var(--text-2)' }}>
                  {mode === 'dark' ? <LightModeIcon fontSize="small" /> : <DarkModeIcon fontSize="small" />}
                </IconButton>
                <Chip
                  label={backendStatus === 'connected' ? '🟢 Live' : '🔴 Offline'}
                  size="small"
                  sx={{
                    bgcolor: backendStatus === 'connected' ? 'rgba(34,197,94,0.1)' : 'rgba(239,68,68,0.1)',
                    color: backendStatus === 'connected' ? '#22c55e' : '#ef4444',
                    fontWeight: 600
                  }}
                />
                
              </Box>
            </Box>
          </Box>

          {/* Page Content */}
          <Box sx={{ p: { xs: 2, md: 4 } }}>
            <AnimatePresence mode="wait">
              {activeTab === 'market' && (
                <motion.div
                  key="market"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.3 }}
                >
                  <MarketDashboard onOpenCompetitors={(ids) => { setFromDashboard({ ids }); setActiveTab('companies'); }} />
                </motion.div>
              )}

              {activeTab === 'companies' && (
                <motion.div
                  key="companies"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.3 }}
                >
                  <Companies key={companiesVisit} onlyIds={fromDashboard?.ids || null} scrollToList={!!fromDashboard} onShowAll={() => setFromDashboard({ ids: null })} />
                </motion.div>
              )}

              {/* Hidden: old Analyze tab (replaced by Companies) */}
              {activeTab === 'analyze' && (
                <motion.div
                  key="analyze"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.3 }}
                >
                  <CompanyDiscovery onUrlsSelect={(urls) => setUrls(urls)} />

                  <Paper sx={{ p: 3, mb: 3, borderRadius: 3 }}>
                    <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 1 }}>
                      Enter Competitor URLs
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                      One URL per line — Analyze competitors
                    </Typography>
                    <TextField
                      fullWidth
                      multiline
                      rows={3}
                      placeholder="https://example.com\nhttps://another-startup.com"
                      value={urls}
                      onChange={(e) => setUrls(e.target.value)}
                      sx={{
                        '& .MuiOutlinedInput-root': {
                          borderRadius: '12px',
                          backgroundColor: 'rgba(255,255,255,0.7)',
                          fontFamily: 'monospace',
                          fontSize: '14px',
                          '&:hover fieldset': { borderColor: '#6366f1' },
                          '&.Mui-focused fieldset': { borderColor: '#6366f1', borderWidth: '2px' }
                        }
                      }}
                    />
                    <Box sx={{ display: 'flex', justifyContent: 'center', alignItems: 'center', mt: 3 }}>
                      <motion.button
                        whileHover={!loading ? { scale: 1.02 } : {}}
                        whileTap={!loading ? { scale: 0.98 } : {}}
                        onClick={handleAnalyze}
                        disabled={loading}
                        style={{
                          padding: '10px 36px',
                          background: loading ? '#94a3b8' : 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)',
                          color: 'white',
                          border: 'none',
                          borderRadius: '10px',
                          cursor: loading ? 'not-allowed' : 'pointer',
                          fontSize: '14px',
                          fontWeight: 600,
                          boxShadow: loading ? 'none' : '0 4px 16px rgba(99,102,241,0.3)',
                          opacity: loading ? 0.7 : 1,
                          transition: 'all 0.2s ease'
                        }}
                      >
                        {loading ? '⏳ Analyzing...' : 'Start Analysis'}
                      </motion.button>
                    </Box>
                  </Paper>

                  {loading && (
                    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                      <Paper sx={{ p: 3, borderRadius: 3, bgcolor: 'rgba(99,102,241,0.04)' }}>
                        <Typography variant="body2" sx={{ fontWeight: 500 }}>AI Agents are working...</Typography>
                        <LinearProgress sx={{ mt: 1, height: 4, borderRadius: 2 }} />
                      </Paper>
                    </motion.div>
                  )}

                  {error && (
                    <motion.div initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }}>
                      <Paper sx={{ p: 2, borderRadius: 3, bgcolor: '#fef2f2', border: '1px solid #fecaca' }}>
                        <Typography variant="body2" color="error"><strong> Error:</strong> {error}</Typography>
                      </Paper>
                    </motion.div>
                  )}

                  {result && (
                    <motion.div
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      transition={{ duration: 0.4 }}
                    >
                      <Grid container spacing={2} sx={{ mb: 3 }}>
                        {[
                          { title: getSizeLabels(cleanedData) || 'Companies', value: analysis?.total_companies || 0, icon: <BusinessIcon />, color: '#6366f1' },
                          { title: 'Technologies', value: totalTech, icon: <CodeIcon />, color: '#8b5cf6' },
                          { title: 'Services', value: analysis?.service_analysis?.total_services || 0, icon: <SettingsIcon />, color: '#a855f7' },
                        ].map((stat, index) => (
                          <Grid item xs={12} sm={4} key={index}>
                            <motion.div
                              initial={{ opacity: 0, y: 10 }}
                              animate={{ opacity: 1, y: 0 }}
                              transition={{ delay: index * 0.05 }}
                            >
                              <Paper sx={{ p: 2, borderRadius: 3, textAlign: 'center' }}>
                                <Avatar sx={{ bgcolor: stat.color, width: 40, height: 40, mx: 'auto', mb: 1 }}>
                                  {stat.icon}
                                </Avatar>
                                <Typography variant="h5" sx={{ fontWeight: 700, color: stat.color }}>
                                  {stat.value}
                                </Typography>
                                <Typography variant="caption" color="text.secondary">
                                  {stat.title}
                                </Typography>
                              </Paper>
                            </motion.div>
                          </Grid>
                        ))}
                      </Grid>

                      <Paper sx={{ p: 3, mb: 3, borderRadius: 3 }}>
                        <Box display="flex" alignItems="center" justifyContent="space-between" mb={2}>
                          <Typography variant="h6" sx={{ fontWeight: 600 }}>
                            <DataUsageIcon sx={{ color: '#6366f1', mr: 1, verticalAlign: 'middle' }} />
                            Raw Data ({rawData.length} companies)
                          </Typography>
                          <Chip label={`${rawData.length} companies`} size="small" sx={{ bgcolor: '#6366f1', color: 'white' }} />
                        </Box>
                        <Divider sx={{ mb: 2 }} />
                        {rawData.length === 0 ? (
                          <Typography variant="body2" color="text.secondary" align="center" sx={{ py: 4 }}>
                            No raw data available. Run an analysis first!
                          </Typography>
                        ) : (
                          rawData.map((item, index) => {
                            const companyName = item.data?.company_name || `Company ${index + 1}`;
                            const isExpanded = expandedRawData[companyName] || false;
                            const data = item.data || {};
                            return (
                              <Accordion
                                key={index}
                                expanded={isExpanded}
                                onChange={() => toggleRawData(companyName)}
                                sx={{
                                  mb: 1,
                                  borderRadius: '12px !important',
                                  border: '1px solid #e2e8f0',
                                  boxShadow: 'none',
                                  '&:before': { display: 'none' }
                                }}
                              >
                                <AccordionSummary expandIcon={<ExpandMoreIcon />} sx={{ borderRadius: '12px' }}>
                                  <Box display="flex" alignItems="center" gap={2} width="100%">
                                    <Avatar sx={{ bgcolor: '#6366f1', width: 28, height: 28, fontSize: 12 }}>{index + 1}</Avatar>
                                    <Box flex={1}>
                                      <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>{companyName}</Typography>
                                      <Typography variant="caption" color="text.secondary">{item.url}</Typography>
                                    </Box>
                                    <Chip
                                      label={item.status === 'success' ? 'Success' : ' Failed'}
                                      size="small"
                                      sx={{
                                        bgcolor: item.status === 'success' ? '#d4edda' : '#f8d7da',
                                        color: item.status === 'success' ? '#155724' : '#721c24'
                                      }}
                                    />
                                  </Box>
                                </AccordionSummary>
                                <AccordionDetails>
                                  {item.status === 'failed' ? (
                                    <Typography color="error" variant="caption">Error: {item.error}</Typography>
                                  ) : (
                                    <Box>
                                      <Grid container spacing={1}>
                                        <Grid item xs={12} md={6}>
                                          <Typography variant="caption" sx={{ fontWeight: 600, color: '#6366f1' }}>Basic Info</Typography>
                                          <Paper sx={{ p: 2, borderRadius: 2, bgcolor: '#f8fafc', mt: 0.5 }}>
                                            <div><strong>Name:</strong> {data.company_name || 'N/A'}</div>
                                            <div><strong>Founded:</strong> {data.founded_year || 'Unknown'}</div>
                                            {getCompanySize(data) !== 'Unknown' && (
                                              <div>
                                                <strong>Size:</strong> {getCompanySize(data)}
                                                {data.company_size?.employee_range && ` (${data.company_size.employee_range})`}
                                              </div>
                                            )}
                                            {data.founders?.length > 0 && (
                                              <div><strong>Founder / CEO:</strong> {data.founders.join(', ')}</div>
                                            )}
                                            {data.headquarters && typeof data.headquarters === 'string' && (
                                              <div><strong>Headquarters:</strong> {data.headquarters}</div>
                                            )}
                                            {data.business_type && (
                                              <div><strong>Type:</strong> {data.business_type}</div>
                                            )}
                                          </Paper>
                                        </Grid>
                                        <Grid item xs={12} md={6}>
                                          <Typography variant="caption" sx={{ fontWeight: 600, color: '#6366f1' }}>About</Typography>
                                          <Paper sx={{ p: 2, borderRadius: 2, bgcolor: '#f8fafc', mt: 0.5 }}>
                                            <ExpandableText text={data.about} limit={150} />
                                          </Paper>
                                        </Grid>
                                      </Grid>
                                      {data.services && data.services.length > 0 && (
                                        <Box sx={{ mt: 2 }}>
                                          <Typography variant="caption" sx={{ fontWeight: 600, color: '#6366f1' }}>
                                            🛠️ Services ({data.services.length})
                                          </Typography>
                                          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
                                            {data.services.slice(0, 5).map((service, i) => (
                                              <Chip key={i} label={service} size="small" sx={{ height: 24 }} />
                                            ))}
                                            {data.services.length > 5 && (
                                              <Chip label={`+${data.services.length - 5}`} size="small" />
                                            )}
                                          </Box>
                                        </Box>
                                      )}
                                      {data.tech_stack && data.tech_stack.length > 0 && (
                                        <Box sx={{ mt: 2 }}>
                                          <Typography variant="caption" sx={{ fontWeight: 600, color: '#6366f1' }}>
                                             Tech Stack
                                          </Typography>
                                          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
                                            {data.tech_stack.map((tech, i) => (
                                              <Chip key={i} label={tech} size="small" sx={{ height: 24 }} />
                                            ))}
                                          </Box>
                                        </Box>
                                      )}
                                    </Box>
                                  )}
                                </AccordionDetails>
                              </Accordion>
                            );
                          })
                        )}
                      </Paper>

                      {cleanedData.length > 0 && (
                        <Box>
                          <Typography variant="h6" sx={{ fontWeight: 600, mb: 2 }}>
                            🏢 Company Analysis
                          </Typography>
                          <Grid container spacing={2}>
                            {cleanedData.map((company, index) => {
                              const isExpanded = expandedCompanies[company.company] || false;
                              const services = company.services || [];
                              const techStack = company.tech_stack || [];
                              const clients = company.clients || {};
                              const clientNames = clients.names || [];
                              const projects = company.projects || [];
                              return (
                                <Grid item xs={12} md={6} key={index}>
                                  <Paper sx={{ p: 2, borderRadius: 3 }}>
                                    <Box display="flex" justifyContent="space-between" alignItems="center" sx={{ cursor: 'pointer' }} onClick={() => toggleExpand(company.company)}>
                                      <Box>
                                        <Typography variant="h6" sx={{ color: '#6366f1', fontWeight: 600, fontSize: '16px' }}>
                                          {company.company || 'Unknown'}
                                        </Typography>
                                        <Typography variant="caption" color="text.secondary">{company.url}</Typography>
                                      </Box>
                                      <motion.button
                                        whileHover={{ scale: 1.05 }}
                                        whileTap={{ scale: 0.95 }}
                                        style={{
                                          background: 'none',
                                          border: 'none',
                                          color: '#6366f1',
                                          cursor: 'pointer',
                                          fontSize: '13px',
                                          fontWeight: 600,
                                          padding: '4px 10px',
                                          borderRadius: '8px'
                                        }}
                                      >
                                        {isExpanded ? '▼' : '▶'}
                                      </motion.button>
                                    </Box>
                                    <Box sx={{ mt: 1, fontSize: '13px', color: '#475569', display: 'flex', gap: 2, flexWrap: 'wrap' }}>
                                      {company.founded_year && company.founded_year !== "Unknown" && (
                                        <span><strong>Founded:</strong> {company.founded_year}</span>
                                      )}
                                      {getCompanySize(company) !== 'Unknown' && (
                                        <span><strong>Size:</strong> {getCompanySize(company)}</span>
                                      )}
                                    </Box>
                                    <Box sx={{ mt: 1 }}>
                                      <Typography variant="caption" sx={{ fontWeight: 600, color: '#475569' }}>🛠️ Services:</Typography>
                                      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5, mt: 0.5 }}>
                                        {services.slice(0, isExpanded ? services.length : 3).map((service, i) => {
                                          const name = typeof service === 'string' ? service : service.name;
                                          return name ? (
                                            <span
                                              key={i}
                                              style={{
                                                display: 'inline-block',
                                                padding: '3px 14px',
                                                borderRadius: '20px',
                                                margin: '2px',
                                                fontSize: '11px',
                                                fontWeight: 500,
                                                background: '#eef2ff',
                                                color: '#6366f1'
                                              }}
                                            >
                                              {name.length > 20 ? name.substring(0, 20) + '...' : name}
                                            </span>
                                          ) : null;
                                        })}
                                        {!isExpanded && services.length > 3 && (
                                          <span
                                            style={{
                                              display: 'inline-block',
                                              padding: '3px 14px',
                                              borderRadius: '20px',
                                              margin: '2px',
                                              fontSize: '11px',
                                              fontWeight: 600,
                                              background: '#e0e7ff',
                                              color: '#6366f1',
                                              cursor: 'pointer'
                                            }}
                                            onClick={(e) => { e.stopPropagation(); toggleExpand(company.company); }}
                                          >
                                            +{services.length - 3}
                                          </span>
                                        )}
                                      </Box>
                                    </Box>
                                    {isExpanded && (
                                      <motion.div
                                        initial={{ opacity: 0, height: 0 }}
                                        animate={{ opacity: 1, height: 'auto' }}
                                        transition={{ duration: 0.3 }}
                                        style={{ marginTop: '12px', fontSize: '13px', color: '#475569' }}
                                      >
                                        {techStack.length > 0 && (
                                          <Box sx={{ mb: 1 }}><strong> Tech:</strong> {techStack.join(', ')}</Box>
                                        )}
                                        {clientNames.length > 0 && (
                                          <Box sx={{ mb: 1 }}>
                                            <strong>Clients:</strong> {clientNames.slice(0, 3).join(', ')}
                                            {clientNames.length > 3 && ` +${clientNames.length - 3}`}
                                          </Box>
                                        )}
                                        {projects.length > 0 && (
                                          <Box sx={{ mb: 1 }}><strong>📋 Projects:</strong> {projects.length}</Box>
                                        )}
                                        {company.about && company.about !== "No about information available" && (
                                          <ExpandableText text={company.about} limit={200} sx={{ mt: 1, color: '#475569', fontSize: '12px' }} />
                                        )}
                                      </motion.div>
                                    )}
                                  </Paper>
                                </Grid>
                              );
                            })}
                          </Grid>
                        </Box>
                      )}
                    </motion.div>
                  )}
                </motion.div>
              )}

              {activeTab === 'comparison' && (
                <motion.div
                  key="comparison"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.3 }}
                >
                  <Comparison />
                </motion.div>
              )}

              {/* Hidden: old Dashboard tab (SWOT, opportunities, roadmap...) */}
              {activeTab === 'dashboard' && (
                <motion.div
                  key="dashboard"
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -10 }}
                  transition={{ duration: 0.3 }}
                >
                  <Dashboard 
                    analysis={analysis}
                    cleanedData={cleanedData}
                    techData={techData}
                    trendingTech={trendingTech}
                    companyCount={companyCount}
                    totalTech={totalTech}
                  />
                </motion.div>
              )}
            </AnimatePresence>
          </Box>
        </Box>
      </Box>
    </ThemeProvider>
  );
}

export default App;
