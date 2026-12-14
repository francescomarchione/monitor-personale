// Tipi minimi per Firebase (SDK "compat", caricato da gstatic) e per Firestore.
export {};

declare global {
  interface DocSnapshot<T> { exists: boolean; id: string; data(): T; }
  interface QuerySnapshot<T> { docs: DocSnapshot<T>[]; }
  interface Query<T> {
    where(field: string, op: '==' | '<' | '<=' | '>' | '>=', value: unknown): Query<T>;
    orderBy(field: string, dir?: 'asc' | 'desc'): Query<T>;
    get(): Promise<QuerySnapshot<T>>;
    onSnapshot(next: (s: QuerySnapshot<T>) => void, error?: (e: unknown) => void): () => void;
  }
  interface DocRef<T> {
    get(): Promise<DocSnapshot<T>>;
    set(data: T): Promise<void>;
    update(data: Partial<T>): Promise<void>;
    delete(): Promise<void>;
  }
  interface Collection<T> extends Query<T> { doc(id: string): DocRef<T>; }
  interface Db {
    doc<T>(path: string): DocRef<T>;
    collection<T>(path: string): Collection<T>;
  }

  interface FirebaseUser { uid: string; displayName: string | null; email: string | null; photoURL: string | null; }
  interface FirebaseAuthError { code?: string; }
  interface FirebaseAuth {
    onAuthStateChanged(cb: (user: FirebaseUser | null) => void): () => void;
    signInWithPopup(provider: unknown): Promise<unknown>;
    signInWithRedirect(provider: unknown): Promise<void>;
    signOut(): Promise<void>;
  }
  interface FirebaseConfig { apiKey: string; authDomain: string; projectId: string; storageBucket: string; messagingSenderId: string; appId: string; }
  interface FirebaseNamespace {
    initializeApp(config: FirebaseConfig): unknown;
    auth: { (): FirebaseAuth; GoogleAuthProvider: new () => unknown };
    firestore(): Db;
  }
  const firebase: FirebaseNamespace;
  interface Window { FIREBASE_CONFIG?: FirebaseConfig; }
}
