import React, { useState } from 'react';
import { Box } from '@mui/material';

// Shows the first `limit` characters with a "Show more" / "Show less" toggle.
const ExpandableText = ({ text, limit = 200, fallback = 'N/A', sx }) => {
  const [open, setOpen] = useState(false);
  if (!text || text === 'No about information available') return <Box sx={sx}>{fallback}</Box>;

  const isLong = text.length > limit;
  const shown = open || !isLong ? text : text.slice(0, text.lastIndexOf(' ', limit) > 0 ? text.lastIndexOf(' ', limit) : limit) + '…';

  return (
    <Box sx={sx}>
      {shown}
      {isLong && (
        <Box
          component="span"
          role="button"
          tabIndex={0}
          onClick={(e) => { e.stopPropagation(); setOpen(!open); }}
          onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen(!open); } }}
          sx={{ ml: 0.5, color: '#6366f1', fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}
        >
          {open ? 'Show less' : 'Show more'}
        </Box>
      )}
    </Box>
  );
};

export default ExpandableText;
