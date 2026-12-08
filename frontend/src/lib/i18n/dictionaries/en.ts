import { coreEn } from './slices/en.core';
import { landingExtrasEn } from './slices/en.landingExtras';
import { authEn } from './slices/en.auth';
import { pagesAEn } from './slices/en.pagesA';
import { pagesBEn } from './slices/en.pagesB';
import { pagesCEn } from './slices/en.pagesC';
import { pagesDEn } from './slices/en.pagesD';
import { shellEn } from './slices/en.shell';
import { miscEn } from './slices/en.misc';
import { flexEn } from './slices/en.flex';
import { docsEn } from './slices/en.docs';

/**
 * English source dictionary. Keys are the single source of truth for translations.
 * Each feature slice owns its own file so parallel work never rewrites the same file.
 */
export const en = {
  ...coreEn,
  ...landingExtrasEn,
  ...authEn,
  ...pagesAEn,
  ...pagesBEn,
  ...pagesCEn,
  ...pagesDEn,
  ...shellEn,
  ...miscEn,
  ...flexEn,
  ...docsEn
};
