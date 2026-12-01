// Numbered pages + "per page" box under a list. Hidden when everything fits on one page.
import React from 'react';
import { Box, FormControl, MenuItem, Pagination, Select, Typography } from '@mui/material';

// Items for the current page. Clamps the page when the list got shorter (e.g. after a delete).
export const pageSlice = (items, page, perPage) => {
  const pageCount = Math.max(1, Math.ceil(items.length / perPage));
  const current = Math.min(page, pageCount);
  return { items: items.slice((current - 1) * perPage, current * perPage), page: current, pageCount };
};

const Pager = ({ total, page, perPage, options, onPage, onPerPage }) => {
  if (total <= options[0]) return null;
  const pageCount = Math.max(1, Math.ceil(total / perPage));
  const from = (page - 1) * perPage + 1;
  const to = Math.min(page * perPage, total);

  return (
    <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 1.5, mt: 2 }}>
      <Typography variant="body2" color="text.secondary">{from}–{to} of {total}</Typography>
      <Pagination
        count={pageCount} page={page} onChange={(_, p) => onPage(p)}
        color="primary" shape="rounded" size="small" siblingCount={1}
      />
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <Typography variant="body2" color="text.secondary">Per page</Typography>
        <FormControl size="small">
          <Select value={perPage} onChange={(e) => onPerPage(Number(e.target.value))} sx={{ fontSize: 14 }}>
            {options.map(n => <MenuItem key={n} value={n}>{n}</MenuItem>)}
          </Select>
        </FormControl>
      </Box>
    </Box>
  );
};

export default Pager;
