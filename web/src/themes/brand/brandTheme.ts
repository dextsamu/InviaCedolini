import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral/built';

/** Neutral theme with the InviaCedolini brand blue as accent (same blue as icon and site). */
export const brandTheme = defineTheme({
  extends: neutralTheme,
  name: 'brand',
  tokens: {
    '--color-accent': ['#1f4e79', '#6fa8dc'],
    '--color-on-accent': ['#ffffff', '#0d1620'],
  },
});
