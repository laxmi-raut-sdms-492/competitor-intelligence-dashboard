// One colour per company size, used for badges (Competitors tab) and the Dashboard donut.
// Checked for colour-blind separation; dark mode uses slightly deeper steps.
export const SIZE_ORDER = ['Startup', 'Small Business', 'Medium Business', 'Enterprise', 'Unknown'];

const LIGHT = { Startup: '#22c55e', 'Small Business': '#3b82f6', 'Medium Business': '#f59e0b', Enterprise: '#8b5cf6', Unknown: '#94a3b8' };
const DARK = { Startup: '#16a34a', 'Small Business': '#3b82f6', 'Medium Business': '#d97706', Enterprise: '#8b5cf6', Unknown: '#64748b' };

export const sizeColor = (size, mode = 'light') => (mode === 'dark' ? DARK : LIGHT)[size] || (mode === 'dark' ? DARK : LIGHT).Unknown;
