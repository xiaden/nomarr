/**
 * Explanation copy for Curate. Drafted from the code; awaiting the user's review.
 */
import type { ReactNode } from "react";

export const CURATE_INTRO: ReactNode = (
  <>
    Tidy the tags your files came with: fix a misspelt artist, fold &ldquo;Hip-Hop&rdquo; and &ldquo;Hip Hop&rdquo;
    together, or pull a few songs out under a better value. Changes land in Nomarr first; your files are updated the
    next time tags are written.
  </>
);

export const CURATE_HOW: ReactNode = (
  <>
    <b>Rename</b> changes one value everywhere it's used; if the new value already exists, the two become one.{" "}
    <b>Merge</b> folds several values into the one you pick, moving every song onto it. <b>Split</b> moves just the
    songs you tick onto a new value and leaves the rest. Nomarr's own <code>nom:</code> tags aren't editable here —
    they come from the models, and your edits would be overwritten by the next analysis.
  </>
);

export const PENDING: ReactNode = (
  <>
    Edits change Nomarr's record of your tags straight away, so search, playlists and Explore see them immediately.
    Writing them puts the same values into the files, so other players see them too.
  </>
);

export const EDIT_SONG: ReactNode = (
  <>
    Change any of a song's own tags. Separate several values with a semicolon (<code>Rock; Pop</code>); clear a box to
    remove that tag. Like every edit here, the file itself is updated on the next tag write.
  </>
);
