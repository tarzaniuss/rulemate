import { createTheme, type MantineColorsTuple } from '@mantine/core';
import '@fontsource/rubik/400.css';
import '@fontsource/rubik/500.css';
import '@fontsource/rubik/600.css';
import '@fontsource/rubik/700.css';
import '@fontsource/unbounded/500.css';
import '@fontsource/unbounded/600.css';
import '@fontsource/unbounded/700.css';
import './theme.css';

/** Style "Б. Коробка з грою" (Vadym, 2026-11-30): warm cardboard neutrals, ink-blue accent, Unbounded headings,
 *  Rubik text. `blue` is the same ink palette so older hard-coded blue references follow the accent. */
const ink: MantineColorsTuple = [
  '#eef0fb', '#dadff5', '#b8c0ee', '#94a1e4', '#7383da', '#5568cf', '#3f50b8', '#2b3a8c', '#222e70', '#1a2356',
];
// light neutrals: warm cardboard
const gray: MantineColorsTuple = [
  '#fbf6ec', '#f3ead9', '#ebe1ce', '#e0d3bc', '#c9bba2', '#a69a86', '#7f7569', '#625a66', '#433c4c', '#262033',
];
// dark neutrals: warm violet-black (0 = text ... 7 = body ... 9 = deepest)
const dark: MantineColorsTuple = [
  '#eee8f2', '#cbc3d3', '#a49cab', '#7e7688', '#453e51', '#353040', '#2a2634', '#201d28', '#17151d', '#100e15',
];

export const theme = createTheme({
  primaryColor: 'ink',
  primaryShade: { light: 7, dark: 5 },
  colors: { ink, blue: ink, gray, dark },
  white: '#fffbf4',
  black: '#262033',
  fontFamily: 'Rubik, system-ui, -apple-system, "Segoe UI", sans-serif',
  headings: { fontFamily: 'Unbounded, Rubik, system-ui, sans-serif', fontWeight: '600' },
  defaultRadius: 'md',
  radius: { xs: '4px', sm: '8px', md: '10px', lg: '14px', xl: '20px' },
  cursorType: 'pointer',
  focusRing: 'auto',
});
