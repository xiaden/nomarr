import type { ReactNode } from "react";
import { Link } from "react-router";

import { useLibraries } from "@/lib/libraries";
import { Card } from "@/ui/Card";

/** True once Nomarr knows that no library holds a song: none is added, or the ones there have not been read. */
export function useNoMusicYet(): boolean {
  const libraries = useLibraries();
  return libraries.data !== undefined && libraries.data.every((library) => library.file_count === 0);
}

/** In place of an area that has nothing to work with yet: why it is empty, and the way to change that. */
export function NoMusicYet({ children }: { children: ReactNode }) {
  return (
    <Card>
      <p>{children}</p>
      <Link className="mt-3 inline-flex min-h-11 items-center text-accent hover:underline" to="/">
        Go to Home
      </Link>
    </Card>
  );
}
