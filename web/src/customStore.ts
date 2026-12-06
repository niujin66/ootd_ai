export type CustomAssetType = "person" | "garment";
export type CustomSlot = "inner_top" | "outerwear" | "bottom";

export interface FitOffset {
  y: number;
  z: number;
  scale: number;
}

export interface StoredCustomAsset {
  id: string;
  assetType: CustomAssetType;
  displayName: string;
  slot: CustomSlot;
  styleTag: string;
  fabricNote: string;
  primaryColor: string;
  glbBuffer: ArrayBuffer;
  createdAt: number;
  fitOffset: FitOffset;
  active?: boolean;
}

export const DEFAULT_FIT_OFFSET: FitOffset = { y: 0, z: 0, scale: 1 };

const DB_NAME = "ootd_atelier_custom_v1";
const DB_VERSION = 1;
const STORE_NAME = "assets";

const memoryFallback = new Map<string, StoredCustomAsset>();

function openCustomDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: "id" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
}

export async function listCustomAssets(): Promise<StoredCustomAsset[]> {
  const db = await openCustomDb();
  if (!db) {
    return [...memoryFallback.values()].sort((a, b) => b.createdAt - a.createdAt);
  }
  return new Promise((resolve) => {
    const tx = db.transaction(STORE_NAME, "readonly");
    const store = tx.objectStore(STORE_NAME);
    const req = store.getAll();
    req.onsuccess = () => {
      const items = (req.result as StoredCustomAsset[]) || [];
      items.sort((a, b) => b.createdAt - a.createdAt);
      resolve(items);
    };
    req.onerror = () => resolve([]);
  });
}

export async function putCustomAsset(asset: StoredCustomAsset): Promise<void> {
  const db = await openCustomDb();
  if (!db) {
    memoryFallback.set(asset.id, asset);
    return;
  }
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    const req = store.put(asset);
    req.onsuccess = () => resolve();
    req.onerror = () => reject(req.error || new Error("保存自定义资产失败"));
  });
}

export async function updateCustomFitOffset(id: string, fitOffset: FitOffset): Promise<void> {
  const all = await listCustomAssets();
  const target = all.find((x) => x.id === id);
  if (!target) return;
  await putCustomAsset({ ...target, fitOffset: { ...fitOffset } });
}

export async function setActiveCustomPerson(personAssetId: string | null): Promise<void> {
  const all = await listCustomAssets();
  for (const item of all) {
    if (item.assetType === "person") {
      const nextActive = personAssetId !== null && item.id === personAssetId;
      if (Boolean(item.active) !== nextActive) {
        await putCustomAsset({ ...item, active: nextActive });
      }
    }
  }
}

export async function deleteCustomAsset(id: string): Promise<void> {
  const db = await openCustomDb();
  if (!db) {
    memoryFallback.delete(id);
    return;
  }
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    const store = tx.objectStore(STORE_NAME);
    const req = store.delete(id);
    req.onsuccess = () => resolve();
    req.onerror = () => reject(req.error || new Error("删除自定义资产失败"));
  });
}
