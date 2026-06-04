/// <reference types="vite/client" />

declare module 'y-protocols/awareness' {
  import { Doc } from 'yjs';

  export class Awareness {
    doc: Doc;
    clientID: number;
    constructor(doc: Doc);
    getLocalState(): Record<string, any> | null;
    setLocalState(state: Record<string, any> | null): void;
    setLocalStateField(field: string, value: any): void;
    getStates(): Map<number, Record<string, any>>;
    on(event: string, handler: (...args: any[]) => void): void;
    off(event: string, handler: (...args: any[]) => void): void;
    destroy(): void;
  }

  export function encodeAwarenessUpdate(awareness: Awareness, clients: number[]): Uint8Array;
  export function applyAwarenessUpdate(awareness: Awareness, update: Uint8Array, origin: any): void;
  export function removeAwarenessStates(awareness: Awareness, clients: number[], origin: any): void;
}
