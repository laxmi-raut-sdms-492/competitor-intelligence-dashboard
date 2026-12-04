import React, { useEffect, useState } from 'react';
import {
  Autocomplete, Box, Typography, TextField, Button, Chip, Paper,
  Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  Checkbox, CircularProgress, Alert, Grid, InputAdornment, Tooltip
} from '@mui/material';
import { motion } from 'framer-motion';
import axios from 'axios';
import { Search, Business, LocationOn } from '@mui/icons-material';
import Pager, { pageSlice } from './common/Pager';
import useKept from '../utils/keptState';

const API_URL = 'http://localhost:8000/api';

// Short address for the table: drop the country and "State 560029" parts at the end,
// then keep the last two parts (area, city). The full address shows on hover.
const COUNTRIES = /^(india|usa|us|united states( of america)?|uk|united kingdom|uae|united arab emirates|canada|australia|singapore|germany)$/i;
const shortAddress = (address) => {
  const parts = String(address || '').split(',').map(p => p.trim()).filter(Boolean);
  while (parts.length > 2 && (COUNTRIES.test(parts[parts.length - 1]) || /\d{4,}/.test(parts[parts.length - 1]))) parts.pop();
  return parts.slice(-2).join(', ');
};

// Live place suggestions (backend asks Photon / OpenStreetMap) after 2 letters and a short pause in typing
const usePlaceSuggestions = (text) => {
  const [places, setPlaces] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const q = text.trim();
    if (q.length < 2) { setPlaces([]); setBusy(false); return undefined; }
    let stale = false;
    setBusy(true);
    const timer = setTimeout(() => {
      axios.get(`${API_URL}/locations`, { params: { q } })
        .then(res => { if (!stale) setPlaces((res.data.suggestions || []).map(p => p.label)); })
        .catch(() => { if (!stale) setPlaces([]); })
        .finally(() => { if (!stale) setBusy(false); });
    }, 300);
    return () => { stale = true; clearTimeout(timer); };
  }, [text]);
  return [places, busy];
};

const CompanyDiscovery = ({ onUrlsSelect }) => {
  // Kept while switching tabs (cleared by a page refresh), see utils/keptState
  const [location, setLocation] = useKept('discovery.location', '');
  const [placeOptions, placesLoading] = usePlaceSuggestions(location);
  const [companyType, setCompanyType] = useKept('discovery.companyType', '');
  const [loading, setLoading] = useKept('discovery.loading', false);
  const [companies, setCompanies] = useKept('discovery.companies', []);
  const [selectedUrls, setSelectedUrls] = useKept('discovery.selectedUrls', []);
  const [error, setError] = useKept('discovery.error', null);
  const [message, setMessage] = useKept('discovery.message', '');
  const [warnings, setWarnings] = useKept('discovery.warnings', []);
  // "Load more": the search is done once; more companies come from the same search
  const [searchId, setSearchId] = useKept('discovery.searchId', null);
  const [hasMore, setHasMore] = useKept('discovery.hasMore', false);
  const [loadingMore, setLoadingMore] = useKept('discovery.loadingMore', false);
  const [removedTotal, setRemovedTotal] = useKept('discovery.removedTotal', 0);
  const [engineLabel, setEngineLabel] = useKept('discovery.engineLabel', '');
  const [page, setPage] = useKept('discovery.page', 1);
  const [perPage, setPerPage] = useKept('discovery.perPage', 10);
  const [filter, setFilter] = useKept('discovery.filter', '');   // search box over the found companies

  const describe = (count, removed, engine) =>
    `Showing ${count} companies found using ${engine}` +
    (removed ? ` (${removed} unrelated ${removed === 1 ? 'business' : 'businesses'} removed by AI check)` : '');

  // Clear button: empty the search boxes and the results (saved competitors are not touched)
  const hasSomethingToClear = !!(location || companyType || companies.length || message || error || warnings.length);
  const handleClear = () => {
    setLocation(''); setCompanyType('');
    setCompanies([]); setSelectedUrls([]); setFilter(''); setPage(1);
    setMessage(''); setError(null); setWarnings([]);
    setSearchId(null); setHasMore(false); setRemovedTotal(0); setEngineLabel('');
  };

  const handleDiscover = async () => {
    if (!location.trim() || !companyType.trim()) {
      setError('Please enter both location and company type');
      return;
    }

    setLoading(true);
    setError(null);
    setMessage('');
    setWarnings([]);
    setCompanies([]);
    setFilter('');
    setSelectedUrls([]);
    setSearchId(null);
    setHasMore(false);
    setRemovedTotal(0);

    try {
      // Use the correct endpoint - v2
      const response = await axios.post(`${API_URL}/discover-companies-v2`, {
        location: location.trim(),
        company_type: companyType.trim()
      });

      console.log('API Response:', response.data);

      setWarnings(response.data.warnings || []);

      if (response.data.error) {
        setError(response.data.error);
      } else {
        const companyList = response.data.companies || [];
        setCompanies(companyList);
        setPage(1);
        const engine = response.data.search_engine === 'serper' ? 'Google' : 'free search';
        const removed = response.data.removed_count || 0;
        setEngineLabel(engine);
        setRemovedTotal(removed);
        setSearchId(response.data.search_id || null);
        setHasMore(!!response.data.has_more);
        setMessage(describe(companyList.length, removed, engine));
        
        if (companyList.length === 0) {
          setError('No companies found. Try different search terms.');
        }
      }
    } catch (err) {
      console.error('Error:', err);
      setError(err.response?.data?.error || 'Failed to discover companies');
    }

    setLoading(false);
  };

  const handleLoadMore = async () => {
    if (!searchId) return;
    setLoadingMore(true);
    setError(null);
    try {
      const response = await axios.post(`${API_URL}/discover-companies-v2/more`, { search_id: searchId });
      if (response.data.error) {
        setError(response.data.error);
        setHasMore(false);
      } else {
        // Add the new companies, skipping any already shown; ticked companies stay ticked
        const shown = new Set(companies.map(c => c.website));
        const added = (response.data.companies || []).filter(c => !shown.has(c.website));
        const all = [...companies, ...added];
        const removed = removedTotal + (response.data.removed_count || 0);
        setCompanies(all);
        if (added.length) setPage(Math.floor(companies.length / perPage) + 1);
        setRemovedTotal(removed);
        setHasMore(!!response.data.has_more);
        setMessage(describe(all.length, removed, engineLabel));
      }
    } catch (err) {
      setError(err.response?.data?.error || 'Failed to load more companies');
    }
    setLoadingMore(false);
  };

  // Search box: match name, website, address or services. Ticked companies stay ticked when hidden.
  const term = filter.trim().toLowerCase();
  const visible = term
    ? companies.filter(c => [c.name, c.website, c.location, c.category, ...(c.services || [])]
        .some(v => (v || '').toLowerCase().includes(term)))
    : companies;
  const visibleUrls = visible.map(c => c.website);
  const allVisibleSelected = visibleUrls.length > 0 && visibleUrls.every(u => selectedUrls.includes(u));
  const someVisibleSelected = visibleUrls.some(u => selectedUrls.includes(u));

  // Header tick box: select / deselect only the companies the search shows
  const handleSelectAll = () => {
    if (allVisibleSelected) {
      setSelectedUrls(prev => prev.filter(u => !visibleUrls.includes(u)));
    } else {
      setSelectedUrls(prev => [...new Set([...prev, ...visibleUrls])]);
    }
  };

  const handleSelectCompany = (website) => {
    setSelectedUrls(prev =>
      prev.includes(website)
        ? prev.filter(w => w !== website)
        : [...prev, website]
    );
  };

  const handleAnalyzeSelected = () => {
    if (selectedUrls.length === 0) {
      setError('Please select at least one company');
      return;
    }
    if (onUrlsSelect) {
      onUrlsSelect(selectedUrls.join('\n'));
    }
    setSelectedUrls([]);
  };

  const popularTypes = ['Software Development', 'Digital Marketing', 'AI Development', 'Web Development', 'Mobile App Development'];
  const popularLocations = ['Pune', 'Bangalore', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Baner, Pune'];

  const paged = pageSlice(visible, page, perPage);

  return (
    <Paper sx={{ p: 3, mb: 3, borderRadius: 3, border: '1px solid var(--border)' }}>
      <Typography variant="h6" sx={{ fontWeight: 600, mb: 2 }}>
        <Search sx={{ mr: 1, color: '#6366f1', verticalAlign: 'middle' }} />
        Company Discovery
      </Typography>

      <Grid container spacing={2}>
        <Grid size={{ xs: 12, md: 5 }}>
          <Autocomplete
            freeSolo
            options={placeOptions}
            filterOptions={(x) => x}
            inputValue={location}
            onInputChange={(_, v) => setLocation(v)}
            loading={placesLoading}
            loadingText="Finding places…"
            noOptionsText="No places found"
            renderInput={(params) => (
              <TextField
                {...params}
                fullWidth
                label="Location"
                placeholder="e.g., Pune, Baner, Pune"
                slotProps={{
                  ...params.slotProps,
                  input: {
                    ...params.slotProps?.input,
                    startAdornment: <LocationOn sx={{ color: '#6366f1', mr: 1 }} />,
                    endAdornment: (
                      <>
                        {placesLoading && <CircularProgress size={16} sx={{ color: '#6366f1' }} />}
                        {params.slotProps?.input?.endAdornment}
                      </>
                    ),
                  },
                }}
              />
            )}
          />
        </Grid>
        <Grid size={{ xs: 12, md: 5 }}>
          <TextField
            fullWidth
            label="Company Type"
            placeholder="e.g., AI Development, Software Development"
            value={companyType}
            onChange={(e) => setCompanyType(e.target.value)}
            InputProps={{
              startAdornment: <Business sx={{ color: '#6366f1', mr: 1 }} />
            }}
          />
        </Grid>
        <Grid size={{ xs: 12, md: 2 }} sx={{ position: 'relative' }}>
          <Button
            fullWidth
            variant="contained"
            onClick={handleDiscover}
            disabled={loading}
            sx={{
              height: '56px',
              background: 'linear-gradient(135deg, #0c0d3d 0%, #230d57 100%)',
              '&:hover': {
                boxShadow: '0 8px 24px rgba(99,102,241,0.4)',
                transform: 'translateY(-2px)'
              },
              // While searching the button is disabled; keep its spinner and text visible (white on dark)
              '&.Mui-disabled': { color: 'rgba(255,255,255,0.9)', opacity: 0.9 }
            }}
          >
            {loading ? (
              <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                <CircularProgress size={20} sx={{ color: 'white' }} />
                Searching…
              </Box>
            ) : 'Discover'}
          </Button>
          {hasSomethingToClear && (
            // Desktop: floats under Discover, beside the quick picks, so nothing below moves when it appears
            <Button fullWidth variant="outlined" onClick={handleClear} disabled={loading}
              sx={{ mt: 1, position: { md: 'absolute' }, top: { md: '100%' }, left: { md: 0 }, zIndex: 1,
                bgcolor: 'var(--surface)', textTransform: 'none', fontWeight: 600, borderColor: 'var(--border)', color: 'var(--text-2)',
                '&:hover': { borderColor: '#6366f1', color: '#6366f1', bgcolor: 'var(--accent-soft)' } }}>
              Clear
            </Button>
          )}
        </Grid>
      </Grid>

      {/* Quick picks: one row for company types, one for cities. The chosen one is highlighted. */}
      {/* Right padding on desktop keeps the chips clear of the floating Clear button */}
      <Box sx={{ mt: 2.5, display: 'flex', flexDirection: 'column', gap: 1.25, pr: { md: 'calc(100% / 6 + 8px)' } }}>
        {[
          { label: 'City', icon: <LocationOn sx={{ fontSize: 16 }} />, items: popularLocations, value: location, set: setLocation, color: '#0d9488' },
          { label: 'Company type', icon: <Business sx={{ fontSize: 16 }} />, items: popularTypes, value: companyType, set: setCompanyType, color: '#6366f1' },
        ].map(row => (
          <Box key={row.label} sx={{ display: 'flex', alignItems: 'center', gap: 1, flexWrap: { xs: 'wrap', md: 'nowrap' } }}>
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5, minWidth: 120, color: row.color }}>
              {row.icon}
              <Typography variant="caption" sx={{ fontWeight: 700, color: 'var(--text-2)' }}>{row.label}</Typography>
            </Box>
            <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.75 }}>
              {row.items.map(item => {
                const selected = row.value === item;
                return (
                  <Chip
                    key={item}
                    label={item}
                    size="small"
                    onClick={() => row.set(selected ? '' : item)}
                    sx={{
                      cursor: 'pointer', fontWeight: 500,
                      bgcolor: selected ? row.color : `${row.color}14`,
                      color: selected ? 'white' : 'var(--text)',
                      border: `1px solid ${row.color}${selected ? '' : '40'}`,
                      '&:hover': { bgcolor: selected ? row.color : `${row.color}26` },
                    }}
                  />
                );
              })}
            </Box>
          </Box>
        ))}
      </Box>

      {warnings.map((w, i) => (
        <Alert key={i} severity="warning" sx={{ mt: 2 }}>
          {w}
        </Alert>
      ))}

      {error && (
        <Alert severity={error.includes('found') ? 'info' : 'error'} sx={{ mt: 2 }}>
          {error}
        </Alert>
      )}

      {message && !error && (
        <Alert severity="info" sx={{ mt: 2 }}>
          {message}
        </Alert>
      )}

      {companies.length > 0 && (
        <Box sx={{ mt: 3}}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 2, flexWrap: 'wrap', mb: 2 }}>
            <Typography variant="subtitle2">
              {term ? `Showing ${visible.length} of ${companies.length} companies` : `Found ${companies.length} companies`}
            </Typography>
            <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', flexWrap: 'wrap' }}>
              <TextField
                size="small" placeholder="Search name, website, address, services"
                value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1); }}
                sx={{ minWidth: 280 }}
                slotProps={{ input: { startAdornment: <InputAdornment position="start"><Search fontSize="small" /></InputAdornment> } }}
              />
              <Button
                variant="contained"
                size="small"
                onClick={handleAnalyzeSelected}
                disabled={selectedUrls.length === 0}
                sx={{
                  color: 'white',
                  background: 'linear-gradient(135deg, #151549 0%, #13092b 100%)',
                  '&:hover': {
                    boxShadow: '0 8px 24px rgba(99,102,241,0.4)'
                  },
                  "&.Mui-disabled": {
                    color: "#fff",
                    background: "linear-gradient(135deg, #101027 0%, #10042b 100%)",
                    opacity: 0.5,
                  }
                }}
              >
                Analyze Selected ({selectedUrls.length})
              </Button>
            </Box>
          </Box>

          <TableContainer component={Paper} sx={{ borderRadius: '10px', border: '1px solid var(--border)' }}>
            <Table size="small">
              <TableHead sx={{ background: 'var(--surface-2)' }}>
                <TableRow>
                  <TableCell padding="checkbox">
                    <Checkbox
                      checked={allVisibleSelected}
                      indeterminate={someVisibleSelected && !allVisibleSelected}
                      onChange={handleSelectAll}
                    />
                  </TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>#</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Company Name</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Website</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Address</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Services</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>Google Rating</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {visible.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={7} sx={{ textAlign: 'center', py: 3, color: 'text.secondary' }}>
                      No companies match “{filter}”
                    </TableCell>
                  </TableRow>
                )}
                {paged.items.map((company, i) => {
                  const index = (paged.page - 1) * perPage + i;
                  return (
                  <motion.tr
                    key={company.website || index}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: i * 0.02 }}
                  >
                    <TableCell padding="checkbox">
                      <Checkbox
                        checked={selectedUrls.includes(company.website)}
                        onChange={() => handleSelectCompany(company.website)}
                      />
                    </TableCell>
                    <TableCell>{index + 1}</TableCell>
                    <TableCell sx={{ fontWeight: 500 }}>
                      <Box sx={{ opacity: company.match === false ? 0.6 : 1 }}>
                        {company.name || 'Unknown'}
                        {company.category && (
                          <Typography variant="caption" color="text.secondary" sx={{ display: 'block' }}>
                            {company.category}
                          </Typography>
                        )}
                      </Box>
                      {company.match === false && (
                        <Box sx={{ mt: 0.5 }}>
                          <Chip label="Not a match" size="small"
                            sx={{ height: 20, fontSize: '10px', bgcolor: 'rgba(239,68,68,0.08)', color: '#b91c1c', fontWeight: 600 }} />
                          {company.match_reason && (
                            <Typography variant="caption" sx={{ display: 'block', color: '#b91c1c', mt: 0.25 }}>
                              {company.match_reason}
                            </Typography>
                          )}
                        </Box>
                      )}
                    </TableCell>
                    <TableCell>
                      <a
                        href={company.website}
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{ color: 'var(--link)', textDecoration: 'none', wordBreak: 'break-all' }}
                      >
                        {company.website}
                      </a>
                    </TableCell>
                    <TableCell sx={{ fontSize: '12px', maxWidth: 220 }}>
                      {company.location ? (
                        <Tooltip title={company.location} placement="top" arrow>
                          <span style={{ cursor: 'help' }}>{shortAddress(company.location)}</span>
                        </Tooltip>
                      ) : '—'}
                    </TableCell>
                    <TableCell>
                      {company.services && company.services.length > 0 ? (
                        <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 0.5 }}>
                          {company.services.slice(0, 2).map((s, i) => (
                            <Chip key={i} label={s} size="small" sx={{ height: 20, fontSize: '10px' }} />
                          ))}
                          {company.services.length > 2 && (
                            <Chip label={`+${company.services.length - 2}`} size="small" sx={{ height: 20, fontSize: '10px' }} />
                          )}
                        </Box>
                      ) : 'N/A'}
                    </TableCell>
                    <TableCell sx={{ whiteSpace: 'nowrap' }}>
                      {company.rating ? (
                        <Box>
                          <Typography variant="body2" sx={{ fontWeight: 600 }}>
                            {company.rating.toFixed(1)} ★
                          </Typography>
                          <Typography variant="caption" color="text.secondary">
                            {company.reviews || 0} {company.reviews === 1 ? 'review' : 'reviews'}
                          </Typography>
                        </Box>
                      ) : (
                        <Typography variant="caption" color="text.secondary">No rating</Typography>
                      )}
                    </TableCell>
                  </motion.tr>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>
          <Pager total={visible.length} page={paged.page} perPage={perPage}
            options={[10, 25, 50]} onPage={setPage} onPerPage={(n) => { setPerPage(n); setPage(1); }} />
          {hasMore && (
            <Box sx={{ display: 'flex', justifyContent: 'center', mt: 2 }}>
              <Button
                variant="outlined"
                onClick={handleLoadMore}
                disabled={loadingMore}
                startIcon={loadingMore ? <CircularProgress size={16} /> : null}
                sx={{ borderRadius: 2, textTransform: 'none' }}
              >
                {loadingMore ? 'Loading more companies…' : 'Load more companies'}
              </Button>
            </Box>
          )}
        </Box>
      )}
    </Paper>
  );
};

export default CompanyDiscovery;
