import { en } from './en';
import { coreId } from './slices/id.core';
import { landingExtrasId } from './slices/id.landingExtras';
import { authId } from './slices/id.auth';
import { pagesAId } from './slices/id.pagesA';
import { pagesBId } from './slices/id.pagesB';
import { pagesCId } from './slices/id.pagesC';
import { pagesDId } from './slices/id.pagesD';
import { shellId } from './slices/id.shell';
import { miscId } from './slices/id.misc';
import { flexId } from './slices/id.flex';
import { docsId } from './slices/id.docs';

export const id = {
  ...coreId,
  ...landingExtrasId,
  ...authId,
  ...pagesAId,
  ...pagesBId,
  ...pagesCId,
  ...pagesDId,
  ...shellId,
  ...miscId,
  ...flexId,
  ...docsId
} satisfies Record<keyof typeof en, string>;
