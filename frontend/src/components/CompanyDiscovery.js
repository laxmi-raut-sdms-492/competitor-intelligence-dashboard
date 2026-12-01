import React, { useState } from 'react';
import {
  Box, Typography, TextField, Button, Chip, Paper,
  Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  Checkbox, CircularProgress, Alert, Grid
} from '@mui/material';
import { motion } from 'framer-motion';
import axios from 'axios';
import { Search, Business, LocationOn } from '@mui/icons-material';
import Pager, { pageSlice } from './common/Pager';

const API_URL = 'http://localhost:8000/api';

const CompanyDiscovery = ({ onUrlsSelect }) => {
  const [location, setLocation] = useState('');
  const [companyType, setCompanyType] = useState('');
  const [loading, setLoading] = useState(false);
  const [companies, setCompanies] = useState([]);
  const [selectedUrls, setSelectedUrls] = useState([]);
  const [error, setError] = useState(null);
  const [message, setMessage] = useState('');
  const [warnings, setWarnings] = useState([]);
  // "Load more": the search is done once; more companies come from the same search
  const [searchId, setSearchId] = useState(null);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [removedTotal, setRemovedTotal] = useState(0);
  const [engineLabel, setEngineLabel] = useState('');
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(10);

  const describe = (count, removed, engine) =>
    `Showing ${count} companies found using ${engine}` +
    (removed ? ` (${removed} unrelated ${removed === 1 ? 'business' : 'businesses'} removed by AI check)` : '');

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

  const handleSelectAll = () => {
    if (selectedUrls.length === companies.length) {
      setSelectedUrls([]);
    } else {
      setSelectedUrls(companies.map(c => c.website));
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

  const paged = pageSlice(companies, page, perPage);

  return (
    <Paper sx={{ p: 3, mb: 3, borderRadius: 3, border: '1px solid var(--border)' }}>
      <Typography variant="h6" sx={{ fontWeight: 600, mb: 2 }}>
        <Search sx={{ mr: 1, color: '#6366f1', verticalAlign: 'middle' }} />
        Company Discovery
      </Typography>

      <Grid container spacing={2}>
        <Grid size={{ xs: 12, md: 5 }}>
          <TextField
            fullWidth
            label="Location"
            placeholder="e.g., Pune, Baner, Pune"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            InputProps={{
              startAdornment: <LocationOn sx={{ color: '#6366f1', mr: 1 }} />
            }}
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
        <Grid size={{ xs: 12, md: 2 }}>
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
        </Grid>
      </Grid>

      {/* Quick picks: one row for company types, one for cities. The chosen one is highlighted. */}
      <Box sx={{ mt: 2.5, display: 'flex', flexDirection: 'column', gap: 1.25 }}>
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
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 2 }}>
            <Typography variant="subtitle2">
              Found {companies.length} companies
            </Typography>
            <Box sx={{ display: 'flex', gap: 1 }}>
              <Button size="small" onClick={handleSelectAll}>
                {selectedUrls.length === companies.length ? 'Deselect All' : 'Select All'}
              </Button>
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
                      checked={selectedUrls.length === companies.length}
                      indeterminate={selectedUrls.length > 0 && selectedUrls.length < companies.length}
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
                        style={{ color: '#0d0d9e', textDecoration: 'none' }}
                      >
                        {company.website}
                      </a>
                    </TableCell>
                    <TableCell sx={{ fontSize: '12px', maxWidth: 220 }}>{company.location || '—'}</TableCell>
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
          <Pager total={companies.length} page={paged.page} perPage={perPage}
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
