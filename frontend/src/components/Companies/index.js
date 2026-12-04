// Competitors tab (shown as "Competitors"; component name kept as Companies):
//   1. Search for companies / paste URLs, then Analyze
//   2. List of every analysed company (saved in the database)
//   3. Click a company -> full profile page with all its important information
// No comparison happens here; that is the Compare tab's job.
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import axios from 'axios';
import useKept from '../../utils/keptState';
import TechTypeChips, { byType } from '../common/TechTypeChips';
import {
  Alert, Autocomplete, Avatar, Box, Button, Chip, CircularProgress, FormControl, Grid, IconButton, InputAdornment,
  InputLabel, LinearProgress, Link, MenuItem, Paper, Select, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TableSortLabel, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography
} from '@mui/material';
import {
  ArrowBack as ArrowBackIcon,
  Business as BusinessIcon,
  CalendarMonth as CalendarIcon,
  Code as CodeIcon,
  DeleteOutlined as DeleteIcon,
  Email as EmailIcon,
  Factory as FactoryIcon,
  Groups as GroupsIcon,
  Handshake as HandshakeIcon,
  Inventory2 as ProductIcon,
  Language as LanguageIcon,
  LocationOn as LocationIcon,
  Person as PersonIcon,
  Phone as PhoneIcon,
  Refresh as RefreshIcon,
  SettingsApplications as ServiceIcon,
  LinkedIn as LinkedInIcon,
  Facebook as FacebookIcon,
  Instagram as InstagramIcon,
  X as XIcon,
  YouTube as YouTubeIcon,
  GitHub as GitHubIcon,
  Search as SearchIcon,
  ViewModule as CardsIcon,
  TableRows as TableIcon,
  FilterAltOff as ClearIcon,
} from '@mui/icons-material';
import Pager, { pageSlice } from '../common/Pager';
import CompanyDiscovery from '../CompanyDiscovery';
import { useTheme } from '@mui/material/styles';
import { sizeColor } from '../../utils/sizeColors';

// Coloured company-size badge: Startup green, Small blue, Medium amber, Enterprise purple
const SizeBadge = ({ size, extra }) => {
  const mode = useTheme().palette.mode;
  if (!size || size === 'Unknown') return null;
  const color = sizeColor(size, mode);
  return (
    <Chip size="small" icon={<GroupsIcon sx={{ color: `${color} !important` }} />}
      label={extra ? `${size} · ${extra}` : size}
      sx={{ bgcolor: `${color}1f`, color: 'var(--text)', border: `1px solid ${color}66`, fontWeight: 600 }} />
  );
};

const API_URL = 'http://localhost:8000/api';

const SOCIAL = {
  linkedin: { label: 'LinkedIn', icon: <LinkedInIcon /> },
  facebook: { label: 'Facebook', icon: <FacebookIcon /> },
  instagram: { label: 'Instagram', icon: <InstagramIcon /> },
  twitter: { label: 'X / Twitter', icon: <XIcon /> },
  youtube: { label: 'YouTube', icon: <YouTubeIcon /> },
  github: { label: 'GitHub', icon: <GitHubIcon /> },
};

const card = { p: 3, borderRadius: 3, border: '1px solid var(--border)', bgcolor: 'var(--surface)' };
const known = (v) => v && v !== 'Unknown' && !(typeof v === 'object' && !Array.isArray(v));
const asText = (v) => (typeof v === 'string' ? v : v?.name || '');
const formatDate = (iso) => (iso ? new Date(iso).toLocaleString('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
}) : '');

// ---------- Small building blocks ----------

const Fact = ({ icon, label, value }) => (
  <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5 }}>
    <Avatar sx={{ width: 36, height: 36, bgcolor: 'var(--accent-soft)', color: '#6366f1' }}>{icon}</Avatar>
    <Box sx={{ minWidth: 0 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="body2" sx={{ fontWeight: 600, color: known(value) ? 'var(--text)' : 'var(--text-3)', wordBreak: 'break-word' }}>
        {known(value) ? value : 'Not found'}
      </Typography>
    </Box>
  </Box>
);

// types: {item: type} turns on the type filter chips (technologies & tools)
const ChipSection = ({ icon, title, items, color = '#6366f1', types }) => {
  const [type, setType] = useState('All');
  const shown = types ? byType(items, types, type) : items;
  return (
  <Paper elevation={0} sx={{ ...card, height: '100%' }}>
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1.5 }}>
      <Box sx={{ color, display: 'flex' }}>{icon}</Box>
      <Typography variant="subtitle1" sx={{ fontWeight: 700 }}>{title}</Typography>
      <Chip size="small" label={items.length} sx={{ ml: 'auto', bgcolor: 'var(--surface-2)', fontWeight: 600 }} />
    </Box>
    {types && items.length > 0 && (
      <TechTypeChips items={items} types={types} value={type} onChange={setType} color={color} sx={{ mb: 1.5 }} />
    )}
    {items.length ? (
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1 }}>
        {shown.map((item, i) => (
          <Chip key={i} label={item}
            sx={{ height: 30, fontSize: 13.5, fontWeight: 500, color: 'var(--text)', bgcolor: `${color}1c`, border: `1px solid ${color}66` }} />
        ))}
      </Box>
    ) : (
      <Typography variant="body2" color="text.secondary" sx={{ fontStyle: 'italic' }}>None found on the website</Typography>
    )}
  </Paper>
  );
};

// ---------- Full company page ----------

const CompanyProfile = ({ companyId, onBack, onReanalyze, reanalyzing, message, onCloseMessage }) => {
  const [company, setCompany] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setCompany(null);
    setError(null);
    axios.get(`${API_URL}/companies/${companyId}`)
      .then(res => setCompany(res.data))
      .catch(e => setError(e.response?.data?.detail || e.message));
  }, [companyId, reanalyzing]);

  if (error) return (
    <Box>
      <Button startIcon={<ArrowBackIcon />} onClick={onBack} sx={{ mb: 2 }}>Back to competitors</Button>
      <Alert severity="error">{error}</Alert>
    </Box>
  );
  if (!company) return <Box sx={{ textAlign: 'center', py: 8 }}><CircularProgress /></Box>;

  const d = company.data || {};
  const size = d.company_size || {};
  const hq = typeof d.headquarters === 'string' ? d.headquarters : '';
  const founders = (d.founders || []).map(asText).filter(Boolean);
  const contact = d.contact || {};
  const social = Object.entries(contact.social || {});
  const clients = (d.clients?.names || (Array.isArray(d.clients) ? d.clients : [])).map(asText).filter(Boolean);

  return (
    <Box>
      <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 1, mb: 2 }}>
        <Button startIcon={<ArrowBackIcon />} onClick={onBack} sx={{ textTransform: 'none', fontWeight: 600 }}>
          Back to competitors
        </Button>
        <Button
          variant="outlined"
          startIcon={reanalyzing ? <CircularProgress size={16} /> : <RefreshIcon />}
          disabled={reanalyzing}
          onClick={() => onReanalyze(company.url)}
          sx={{ textTransform: 'none', fontWeight: 600, borderRadius: 2 }}
        >
          {reanalyzing ? 'Re-analyzing…' : 'Re-analyze'}
        </Button>
      </Box>

      {/* Result of Re-analyze (e.g. "the website blocked us, the previous data was kept") */}
      {message && !reanalyzing && (
        <Alert severity={message.severity} onClose={onCloseMessage} sx={{ mb: 2, borderRadius: 3 }}>{message.text}</Alert>
      )}

      {/* Header */}
      <Paper elevation={0} sx={{ ...card, mb: 3, background: 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)', color: 'white', border: 'none' }}>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, flexWrap: 'wrap' }}>
          <Avatar sx={{ width: 56, height: 56, bgcolor: 'rgba(255,255,255,0.2)', fontSize: 24, fontWeight: 700 }}>
            {(company.name || '?').charAt(0).toUpperCase()}
          </Avatar>
          <Box sx={{ minWidth: 0, flex: 1 }}>
            <Typography variant="h4" sx={{ fontWeight: 800, wordBreak: 'break-word' }}>{company.name}</Typography>
            <Link href={company.url} target="_blank" rel="noopener" sx={{ color: 'rgba(255,255,255,0.9)', wordBreak: 'break-all' }}>
              {company.url}
            </Link>
          </Box>
        </Box>
        <Typography variant="body1" sx={{ mt: 2, opacity: 0.95, lineHeight: 1.7 }}>
          {d.about || d.meta_description || 'No description found on the website.'}
        </Typography>
        <Typography variant="caption" sx={{ display: 'block', mt: 1.5, opacity: 0.8 }}>
          Last analyzed {formatDate(company.updated_at)}
          {d.pages_read?.length ? ` · ${d.pages_read.length} ${d.pages_read.length === 1 ? 'page' : 'pages'} read` : ''}
          {d.read_by && d.read_by !== 'basic' ? ' · read with AI' : ' · read without AI'}
        </Typography>
      </Paper>

      {d.pages_blocked?.length > 0 && (
        <Alert severity="warning" sx={{ mb: 3, borderRadius: 3 }}>
          Only {d.pages_read?.length || 0} {d.pages_read?.length === 1 ? 'page was' : 'pages were'} read: the website
          started refusing our requests (too many requests), so some details may be missing.
          Try Re-analyze in a few minutes.
        </Alert>
      )}

      {/* Basic facts */}
      <Paper elevation={0} sx={{ ...card, mb: 3 }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 2 }}>Basic facts</Typography>
        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}><Fact icon={<CalendarIcon fontSize="small" />} label="Founded" value={d.founded_year} /></Grid>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}>
            <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5 }}>
              <Avatar sx={{ width: 36, height: 36, bgcolor: 'var(--accent-soft)', color: '#6366f1' }}><GroupsIcon fontSize="small" /></Avatar>
              <Box>
                <Typography variant="caption" color="text.secondary">Company size</Typography>
                <Box sx={{ mt: 0.25 }}>
                  {size.category && size.category !== 'Unknown'
                    ? <SizeBadge size={size.category} extra={size.employee_range || (size.employees ? `~${size.employees} employees` : '')} />
                    : <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text-3)' }}>Not found</Typography>}
                </Box>
              </Box>
            </Box>
          </Grid>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}><Fact icon={<LocationIcon fontSize="small" />} label="Headquarters" value={hq} /></Grid>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}><Fact icon={<PersonIcon fontSize="small" />} label="Founders / leaders" value={founders.join(', ')} /></Grid>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}><Fact icon={<BusinessIcon fontSize="small" />} label="Business type" value={d.business_type} /></Grid>
          <Grid size={{ xs: 12, sm: 6, md: 4 }}><Fact icon={<LanguageIcon fontSize="small" />} label="Website" value={company.url} /></Grid>
        </Grid>
      </Paper>

      {/* What they offer */}
      <Grid container spacing={3} sx={{ mb: 3 }}>
        <Grid size={{ xs: 12, md: 6 }}><ChipSection icon={<ServiceIcon />} title="Services" items={d.services || []} color="#6366f1" /></Grid>
        <Grid size={{ xs: 12, md: 6 }}><ChipSection icon={<ProductIcon />} title="Products" items={(d.products || []).map(asText).filter(Boolean)} color="#8b5cf6" /></Grid>
        <Grid size={{ xs: 12, md: 6 }}><ChipSection icon={<CodeIcon />} title="Technologies & tools" items={(d.tech_stack || []).map(asText).filter(Boolean)} color="#0ea5e9" types={company.tech_types || {}} /></Grid>
        <Grid size={{ xs: 12, md: 6 }}><ChipSection icon={<FactoryIcon />} title="Industries they serve" items={(d.industry || []).map(asText).filter(Boolean)} color="#f59e0b" /></Grid>
        <Grid size={{ xs: 12 }}><ChipSection icon={<HandshakeIcon />} title="Clients" items={clients} color="#16a34a" /></Grid>
      </Grid>

      {/* Contact */}
      <Paper elevation={0} sx={{ ...card }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 700, mb: 2 }}>Contact &amp; social</Typography>
        <Grid container spacing={2.5}>
          <Grid size={{ xs: 12, md: 4 }}>
            <Box sx={{ display: 'flex', gap: 1, alignItems: 'flex-start' }}>
              <EmailIcon sx={{ color: '#6366f1', mt: 0.25 }} fontSize="small" />
              <Box sx={{ minWidth: 0 }}>
                <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text-2)', mb: 0.25 }}>Email</Typography>
                {(contact.emails || []).length ? contact.emails.map(e => (
                  <Typography key={e} sx={{ fontSize: 15, fontWeight: 500, wordBreak: 'break-all' }}>
                    <Link href={`mailto:${e}`} underline="hover">{e}</Link>
                  </Typography>
                )) : <Typography variant="body2" color="text.secondary">Not found</Typography>}
              </Box>
            </Box>
          </Grid>
          <Grid size={{ xs: 12, md: 4 }}>
            <Box sx={{ display: 'flex', gap: 1, alignItems: 'flex-start' }}>
              <PhoneIcon sx={{ color: '#6366f1', mt: 0.25 }} fontSize="small" />
              <Box>
                <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text-2)', mb: 0.25 }}>Phone</Typography>
                {(contact.phones || []).length ? contact.phones.map(p => (
                  <Typography key={p} sx={{ fontSize: 15, fontWeight: 500 }}><Link href={`tel:${p.replace(/[^\d+]/g, '')}`} underline="hover">{p}</Link></Typography>
                )) : <Typography variant="body2" color="text.secondary">Not found</Typography>}
              </Box>
            </Box>
          </Grid>
          <Grid size={{ xs: 12, md: 4 }}>
            <Typography variant="body2" sx={{ fontWeight: 600, color: 'var(--text-2)', mb: 0.25 }}>Social media</Typography>
            {social.length ? (
              <Box sx={{ display: 'flex', gap: 0.5, flexWrap: 'wrap', mt: 0.5 }}>
                {social.map(([name, url]) => (
                  <Tooltip key={name} title={SOCIAL[name]?.label || name}>
                    <IconButton component="a" href={url} target="_blank" rel="noopener"
                      sx={{ bgcolor: 'var(--accent-soft)', color: '#4f46e5', '&:hover': { bgcolor: '#6366f1', color: '#fff' } }}>
                      {SOCIAL[name]?.icon || <LanguageIcon />}
                    </IconButton>
                  </Tooltip>
                ))}
              </Box>
            ) : <Typography variant="body2" color="text.secondary">Not found</Typography>}
            {contact.contact_page && (
              <Typography variant="body2" sx={{ mt: 1 }}>
                <Link href={contact.contact_page} target="_blank" rel="noopener">Contact page →</Link>
              </Typography>
            )}
          </Grid>
        </Grid>
      </Paper>

    </Box>
  );
};

// ---------- List of saved companies ----------

const shortUrl = (url) => url.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '');
const SIZE_RANK = { Startup: 1, 'Small Business': 2, 'Medium Business': 3, Enterprise: 4 };
const yearOf = (c) => (/^\d{4}$/.test(c.founded_year || '') ? Number(c.founded_year) : null);

const SORTS = {
  newest: { label: 'Recently analyzed', fn: (a, b) => (b.updated_at || '').localeCompare(a.updated_at || '') },
  name: { label: 'Name (A–Z)', fn: (a, b) => a.name.localeCompare(b.name) },
  oldest_company: { label: 'Oldest company first', fn: (a, b) => (yearOf(a) ?? 9999) - (yearOf(b) ?? 9999) },
  services: { label: 'Most services', fn: (a, b) => b.services_count - a.services_count },
  size: { label: 'Biggest first', fn: (a, b) => (SIZE_RANK[b.size] || 0) - (SIZE_RANK[a.size] || 0) },
};

// Table columns: clicking a header sorts by it
const COLUMNS = [
  { key: 'name', label: 'Company', fn: SORTS.name.fn },
  { key: 'city', label: 'Location', fn: (a, b) => (a.city || '~').localeCompare(b.city || '~') },
  { key: 'size', label: 'Size', fn: (a, b) => (SIZE_RANK[a.size] || 9) - (SIZE_RANK[b.size] || 9) },
  { key: 'founded', label: 'Founded', fn: SORTS.oldest_company.fn },
  { key: 'services', label: 'Services', fn: (a, b) => a.services_count - b.services_count },
  { key: 'industries', label: 'Industries', fn: (a, b) => (a.industries?.length || 0) - (b.industries?.length || 0) },
];

const DeleteButton = ({ company, onDelete }) => (
  <Tooltip title="Delete">
    <IconButton size="small" onClick={(e) => { e.stopPropagation(); onDelete(company); }} sx={{ color: 'var(--text-3)', '&:hover': { color: '#ef4444' } }}>
      <DeleteIcon fontSize="small" />
    </IconButton>
  </Tooltip>
);

const CompanyCards = ({ companies, onOpen, onDelete }) => (
  <Grid container spacing={2}>
    {companies.map(c => (
      <Grid size={{ xs: 12, sm: 6, lg: 4 }} key={c.id}>
        <Paper
          elevation={0}
          onClick={() => onOpen(c.id)}
          sx={{
            ...card, p: 2.5, height: '100%', cursor: 'pointer', transition: 'all 0.2s ease',
            '&:hover': { borderColor: '#6366f1', boxShadow: '0 8px 24px rgba(99,102,241,0.12)', transform: 'translateY(-2px)' },
          }}
        >
          <Box sx={{ display: 'flex', alignItems: 'flex-start', gap: 1.5 }}>
            <Avatar sx={{ bgcolor: 'var(--accent-soft)', color: '#6366f1', fontWeight: 700 }}>{(c.name || '?').charAt(0).toUpperCase()}</Avatar>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.3, wordBreak: 'break-word' }}>{c.name}</Typography>
              <Typography variant="caption" color="text.secondary" sx={{ wordBreak: 'break-all' }}>{shortUrl(c.url)}</Typography>
            </Box>
            <DeleteButton company={c} onDelete={onDelete} />
          </Box>
          {c.about && (
            <Typography variant="body2" sx={{ mt: 1.5, color: 'var(--text-2)', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
              {c.about}
            </Typography>
          )}
          <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75, mt: 1.5 }}>
            {c.city && <Chip size="small" icon={<LocationIcon />} label={c.city} />}
            <SizeBadge size={c.size} extra={c.employees} />
            {yearOf(c) && <Chip size="small" icon={<CalendarIcon />} label={`Founded ${c.founded_year}`} />}
            <Chip size="small" icon={<ServiceIcon />} label={`${c.services_count} services`} />
          </Box>
        </Paper>
      </Grid>
    ))}
  </Grid>
);

const TABLE_PAGE_SIZES = [10, 25, 50];
const CARD_PAGE_SIZES = [12, 24, 48];

const CompanyTable = ({ companies, onOpen, onDelete, page, setPage }) => {
  const [sortBy, setSortBy] = useState('name');
  const [dir, setDir] = useState('asc');
  const [perPage, setPerPage] = useState(TABLE_PAGE_SIZES[0]);
  const col = COLUMNS.find(c => c.key === sortBy);
  const sorted = [...companies].sort((a, b) => (dir === 'asc' ? 1 : -1) * col.fn(a, b));
  const { items: rows, page: current } = pageSlice(sorted, page, perPage);
  const clickHeader = (key) => {
    if (key === sortBy) setDir(dir === 'asc' ? 'desc' : 'asc');
    else { setSortBy(key); setDir('asc'); }
    setPage(1);
  };

  return (
    <>
    <TableContainer component={Paper} elevation={0} sx={{ ...card, p: 0, overflowX: 'auto' }}>
      <Table size="small">
        <TableHead>
          <TableRow sx={{ bgcolor: 'var(--surface-2)' }}>
            {COLUMNS.map(c => (
              <TableCell key={c.key} sx={{ fontWeight: 700, whiteSpace: 'nowrap' }}>
                <TableSortLabel active={sortBy === c.key} direction={sortBy === c.key ? dir : 'asc'} onClick={() => clickHeader(c.key)}>
                  {c.label}
                </TableSortLabel>
              </TableCell>
            ))}
            <TableCell />
          </TableRow>
        </TableHead>
        <TableBody>
          {rows.map(c => (
            <TableRow key={c.id} hover onClick={() => onOpen(c.id)} sx={{ cursor: 'pointer' }}>
              <TableCell>
                <Typography variant="body2" sx={{ fontWeight: 600 }}>{c.name}</Typography>
                <Typography variant="caption" color="text.secondary">{shortUrl(c.url)}</Typography>
              </TableCell>
              <TableCell>{c.city || '—'}</TableCell>
              <TableCell sx={{ whiteSpace: 'nowrap' }}>{c.size && c.size !== 'Unknown' ? <SizeBadge size={c.size} /> : '—'}</TableCell>
              <TableCell>{yearOf(c) || '—'}</TableCell>
              <TableCell>{c.services_count}</TableCell>
              <TableCell sx={{ maxWidth: 260 }}>
                <Typography variant="body2" noWrap title={(c.industries || []).join(', ')}>{(c.industries || []).join(', ') || '—'}</Typography>
              </TableCell>
              <TableCell align="right"><DeleteButton company={c} onDelete={onDelete} /></TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
    <Pager total={sorted.length} page={current} perPage={perPage} options={TABLE_PAGE_SIZES}
      onPage={setPage} onPerPage={(n) => { setPerPage(n); setPage(1); }} />
    </>
  );
};

const PagedCards = ({ companies, onOpen, onDelete, page, setPage }) => {
  const [perPage, setPerPage] = useState(CARD_PAGE_SIZES[0]);
  const { items, page: current } = pageSlice(companies, page, perPage);
  return (
    <>
      <CompanyCards companies={items} onOpen={onOpen} onDelete={onDelete} />
      <Pager total={companies.length} page={current} perPage={perPage} options={CARD_PAGE_SIZES}
        onPage={setPage} onPerPage={(n) => { setPerPage(n); setPage(1); }} />
    </>
  );
};

const FilterSelect = ({ label, value, onChange, options, minWidth = 150 }) => (
  <FormControl size="small" sx={{ minWidth }}>
    <InputLabel>{label}</InputLabel>
    <Select label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <MenuItem value=""><em>All</em></MenuItem>
      {options.map(o => <MenuItem key={o} value={o}>{o}</MenuItem>)}
    </Select>
  </FormControl>
);

// Search + filters + sort + cards/table switch over the saved companies
const CompanyBrowser = ({ companies, onOpen, onDelete }) => {
  const [query, setQuery] = useState('');
  const [city, setCity] = useState('');
  const [size, setSize] = useState('');
  const [industry, setIndustry] = useState('');
  const [sort, setSort] = useState('newest');
  const [page, setPage] = useState(1);
  const [view, setView] = useState(() => {
    try { return localStorage.getItem('companiesView') || 'cards'; } catch { return 'cards'; }
  });
  const changeView = (_, v) => {
    if (!v) return;
    setView(v);
    try { localStorage.setItem('companiesView', v); } catch { /* not available: fine */ }
  };

  const cities = useMemo(() => [...new Set(companies.map(c => c.city).filter(Boolean))].sort(), [companies]);
  const sizes = useMemo(() => Object.keys(SIZE_RANK).concat('Unknown').filter(s => companies.some(c => (c.size || 'Unknown') === s)), [companies]);
  const industries = useMemo(() => [...new Set(companies.flatMap(c => c.industries || []))].sort(), [companies]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return companies
      .filter(c => !q || [c.name, c.url, c.city, c.headquarters].some(v => (v || '').toLowerCase().includes(q)))
      .filter(c => !city || c.city === city)
      .filter(c => !size || (c.size || 'Unknown') === size)
      .filter(c => !industry || (c.industries || []).includes(industry))
      .sort(SORTS[sort].fn);
  }, [companies, query, city, size, industry, sort]);

  useEffect(() => { setPage(1); }, [query, city, size, industry, sort, view]);

  const filtered = query || city || size || industry;

  return (
    <Box>
      <Paper elevation={0} sx={{ ...card, p: 2, mb: 2 }}>
        <Box sx={{ display: 'flex', gap: 1.5, flexWrap: 'wrap', alignItems: 'center' }}>
          <TextField
            size="small" placeholder="Search companies" value={query} onChange={(e) => setQuery(e.target.value)}
            sx={{ flex: 1, minWidth: 220 }}
            slotProps={{ input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }}
          />
          <FilterSelect label="Location" value={city} onChange={setCity} options={cities} />
          <FilterSelect label="Size" value={size} onChange={setSize} options={sizes} />
          <FilterSelect label="Industry" value={industry} onChange={setIndustry} options={industries} minWidth={170} />
          {view === 'cards' && (
            <FormControl size="small" sx={{ minWidth: 180 }}>
              <InputLabel>Sort by</InputLabel>
              <Select label="Sort by" value={sort} onChange={(e) => setSort(e.target.value)}>
                {Object.entries(SORTS).map(([k, v]) => <MenuItem key={k} value={k}>{v.label}</MenuItem>)}
              </Select>
            </FormControl>
          )}
          <ToggleButtonGroup size="small" exclusive value={view} onChange={changeView}>
            <ToggleButton value="cards" aria-label="Cards"><Tooltip title="Cards"><CardsIcon fontSize="small" /></Tooltip></ToggleButton>
            <ToggleButton value="table" aria-label="Table"><Tooltip title="Table"><TableIcon fontSize="small" /></Tooltip></ToggleButton>
          </ToggleButtonGroup>
        </Box>
        <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 1.5, flexWrap: 'wrap' }}>
          <Typography variant="body2" color="text.secondary">
            Showing <b style={{ color: 'var(--text)' }}>{shown.length}</b> of {companies.length} companies
            {view === 'table' ? ' · click a column header to sort' : ''}
          </Typography>
          {filtered ? (
            <Button size="small" startIcon={<ClearIcon />} onClick={() => { setQuery(''); setCity(''); setSize(''); setIndustry(''); }}
              sx={{ textTransform: 'none', fontWeight: 600 }}>
              Clear filters
            </Button>
          ) : null}
        </Box>
      </Paper>

      {shown.length === 0 ? (
        <Paper elevation={0} sx={{ ...card, textAlign: 'center', py: 4 }}>
          <Typography variant="body2" color="text.secondary">No companies match these filters.</Typography>
        </Paper>
      ) : view === 'table' ? (
        <CompanyTable companies={shown} onOpen={onOpen} onDelete={onDelete} page={page} setPage={setPage} />
      ) : (
        <PagedCards companies={shown} onOpen={onOpen} onDelete={onDelete} page={page} setPage={setPage} />
      )}
    </Box>
  );
};

// ---------- The tab ----------

// onlyIds: company ids sent from the Dashboard (its filters); null = show every company
// scrollToList: opened from the Dashboard's Competitors card, so jump down to the list
const Companies = ({ onlyIds = null, scrollToList = false, onShowAll }) => {
  const analyzeBoxRef = useRef(null);   // the URL box, scrolled to after "Analyze Selected"
  const [urlDraft, setUrlDraft] = useState('');   // URL being typed, not yet a tag
  // Kept while switching tabs (cleared by a page refresh), see utils/keptState
  const [urls, setUrls] = useKept('companies.urls', '');
  const [loading, setLoading] = useKept('companies.loading', false);
  const [message, setMessage] = useKept('companies.message', null);   // {severity, text}
  const [companies, setCompanies] = useState([]);
  const [listError, setListError] = useState(null);
  const [listLoading, setListLoading] = useState(true);
  const [openId, setOpenId] = useState(null);             // company shown as a full page

  const loadCompanies = useCallback(async () => {
    try {
      const res = await axios.get(`${API_URL}/companies`);
      setCompanies(res.data.companies || []);
      setListError(null);
    } catch (e) {
      setListError(e.response?.data?.detail || 'Could not load saved companies');
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => { loadCompanies(); }, [loadCompanies]);

  const listed = useMemo(
    () => (onlyIds ? companies.filter(c => onlyIds.includes(c.id)) : companies),
    [companies, onlyIds]
  );
  // Coming from the Dashboard: jump down to the list once it has loaded (only once, not on "Show all")
  useEffect(() => {
    if (scrollToList && !listLoading) document.getElementById('analyzed-competitors')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [listLoading]);

  // force = read the website again even if it was analyzed in the last 7 days (Re-analyze)
  const analyze = async (urlText, force = false) => {
    const urlList = urlText.split('\n').map(u => u.trim()).filter(Boolean);
    if (!urlList.length) {
      setMessage({ severity: 'warning', text: 'Please enter at least one website URL.' });
      return false;
    }
    setLoading(true);
    setMessage(null);
    try {
      const res = await axios.post(`${API_URL}/analyze`, { urls: urlList, force });
      const scraped = res.data.results?.EnhancedScraperAgent?.scraped_data || [];
      const failed = scraped.filter(s => s.status !== 'success');
      const ok = scraped.length - failed.length;
      const parts = [`${ok} of ${scraped.length} ${scraped.length === 1 ? 'website' : 'websites'} analyzed.`];
      const reused = res.data.reused || 0;
      if (reused) parts.push(`${reused} of them ${reused === 1 ? 'was' : 'were'} analyzed in the last 7 days, so the saved data was used. Open the company and click Re-analyze for fresh data.`);
      if (failed.length) parts.push(`Could not read: ${failed.map(f => `${f.url} (${f.error || 'error'})`).join('; ')}.`);
      const kept = res.data.kept_previous || [];
      if (kept.length) parts.push(`The website blocked us part-way this time (${kept.join(', ')}), so the previous, fuller data was kept. Try Re-analyze again later.`);
      if (ok && !res.data.saved && !kept.length) parts.push('They could not be saved: the database is not available.');
      setMessage({ severity: failed.length || kept.length || (ok && !res.data.saved) ? 'warning' : 'success', text: parts.join(' ') });
      await loadCompanies();
      return true;
    } catch (e) {
      setMessage({ severity: 'error', text: e.response?.data?.detail || e.message });
      return false;
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (company) => {
    if (!window.confirm(`Delete ${company.name} from the saved competitors?`)) return;
    try {
      await axios.delete(`${API_URL}/companies/${company.id}`);
      setCompanies(prev => prev.filter(c => c.id !== company.id));
    } catch (e) {
      setMessage({ severity: 'error', text: `Could not delete: ${e.response?.data?.detail || e.message}` });
    }
  };

  if (openId) {
    return (
      <CompanyProfile
        companyId={openId}
        onBack={() => { setOpenId(null); setMessage(null); }}
        onReanalyze={(url) => analyze(url, true)}
        reanalyzing={loading}
        message={message}
        onCloseMessage={() => setMessage(null)}
      />
    );
  }

  return (
    <Box>
      {/* 1. Find companies: "Analyze Selected" fills the box below and scrolls down to it */}
      <CompanyDiscovery onUrlsSelect={(selected) => {
        setUrls(selected);
        setTimeout(() => analyzeBoxRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 50);
      }} />

      <Paper ref={analyzeBoxRef} elevation={0} sx={{ ...card, mb: 3 }}>
        <Typography variant="subtitle1" sx={{ fontWeight: 600, mb: 0.5 }}>Company websites to analyze</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Type a URL and press Enter, or paste several at once. Click ✕ on a URL to remove it.
        </Typography>
        {/* Each URL is a tag. Kept as "one URL per line" text in `urls`, which analyze() reads */}
        <Autocomplete
          multiple freeSolo autoSelect
          options={[]}
          value={urls.split('\n').map(u => u.trim()).filter(Boolean)}
          onChange={(_, list) => setUrls([...new Set(list.map(u => u.trim()).filter(Boolean))].join('\n'))}
          inputValue={urlDraft}
          onInputChange={(_, v) => {
            // A paste (or typing a space / comma) with several URLs: turn each into a tag
            const parts = v.split(/[\s,]+/);
            if (parts.length > 1) {
              const list = urls.split('\n').map(u => u.trim()).filter(Boolean);
              setUrls([...new Set([...list, ...parts.slice(0, -1).filter(Boolean)])].join('\n'));
              setUrlDraft(parts[parts.length - 1]);
            } else {
              setUrlDraft(v);
            }
          }}
          renderInput={(params) => (
            <TextField {...params} placeholder={urls.trim() ? 'Add another URL' : 'https://example.com'} />
          )}
          sx={{ '& .MuiOutlinedInput-root': { borderRadius: '12px', fontFamily: 'monospace', fontSize: '14px', minHeight: 96, alignItems: 'flex-start' } }}
        />
        <Box sx={{ display: 'flex', justifyContent: 'center', mt: 2.5 }}>
          <Button
            variant="contained"
            disabled={loading}
            onClick={async () => {
              const text = [urls, urlDraft].map(u => u.trim()).filter(Boolean).join('\n');   // include a URL still being typed
              setUrlDraft('');
              if (await analyze(text)) setUrls('');
              else setUrls(text);
            }}
            sx={{ px: 5, py: 1.2, borderRadius: 2.5, fontWeight: 600, textTransform: 'none',
              background: 'linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%)' }}
          >
            {loading ? 'Analyzing…' : 'Analyze'}
          </Button>
        </Box>
        {loading && (
          <Box sx={{ mt: 2 }}>
            <Typography variant="body2" color="text.secondary">Reading the websites… this can take a minute or two per company.</Typography>
            <LinearProgress sx={{ mt: 1, height: 4, borderRadius: 2 }} />
          </Box>
        )}
      </Paper>

      {message && <Alert severity={message.severity} onClose={() => setMessage(null)} sx={{ mb: 3, borderRadius: 3 }}>{message.text}</Alert>}

      {/* 2. Saved companies */}
      <Box id="analyzed-competitors" sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 2, scrollMarginTop: 16 }}>
        <Typography variant="h6" sx={{ fontWeight: 700 }}>Analyzed competitors</Typography>
        <Chip size="small" label={companies.length} sx={{ bgcolor: 'var(--accent-soft)', color: '#6366f1', fontWeight: 700 }} />
        <Typography variant="body2" color="text.secondary" sx={{ ml: 1 }}>Click a company to see everything about it</Typography>
      </Box>

      {onlyIds && !listLoading && !listError && (
        <Alert
          severity="info" sx={{ mb: 2, borderRadius: 3 }}
          action={<Button color="inherit" size="small" onClick={onShowAll} sx={{ textTransform: 'none', fontWeight: 600 }}>Show all</Button>}
        >
          Showing {listed.length} {listed.length === 1 ? 'company' : 'companies'} from your Dashboard filters.
        </Alert>
      )}

      {listLoading ? (
        <Box sx={{ textAlign: 'center', py: 4 }}><CircularProgress size={28} /></Box>
      ) : listError ? (
        <Alert severity="error" sx={{ borderRadius: 3 }}>{listError}</Alert>
      ) : companies.length === 0 ? (
        <Paper elevation={0} sx={{ ...card, textAlign: 'center', py: 5 }}>
          <BusinessIcon sx={{ fontSize: 40, color: 'var(--border)' }} />
          <Typography variant="body1" sx={{ mt: 1, fontWeight: 600 }}>No competitors yet</Typography>
          <Typography variant="body2" color="text.secondary">Search or paste website URLs above, then click Analyze.</Typography>
        </Paper>
      ) : (
        <CompanyBrowser companies={listed} onOpen={setOpenId} onDelete={handleDelete} />
      )}
    </Box>
  );
};

export default Companies;
