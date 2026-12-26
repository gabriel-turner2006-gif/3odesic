import { create } from 'zustand';

/** A message over the graph that doesn't stop anything (a link that couldn't be opened). */
export const useNotice = create<{ text: string | null }>(() => ({ text: null }));

export function notify(text: string | null): void {
  useNotice.setState({ text });
}
