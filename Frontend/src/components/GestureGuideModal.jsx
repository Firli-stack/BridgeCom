import { useState } from "react";
import { BookIcon } from "./Icons";

export function GestureGuideModal({ isOpen, onClose, gestures, loading }) {
  const [search, setSearch] = useState("");

  if (!isOpen) return null;

  const filtered = gestures.filter((g) =>
    g.name.toLowerCase().includes(search.trim().toLowerCase())
  );

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-3xl max-h-[85vh] flex flex-col shadow-2xl overflow-hidden">
        <div className="p-4 border-b border-slate-700 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-base sm:text-lg font-bold text-white flex items-center gap-2">
              <BookIcon size={18} className="text-blue-400" />
              <span>Panduan Katalog Gestur BISINDO</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Daftar kosakata isyarat dan contoh video peragaan yang didukung sistem
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white text-xl font-bold px-2 py-1"
            aria-label="Tutup panduan"
          >
            ×
          </button>
        </div>

        <div className="p-3 border-b border-slate-800">
          <input
            type="text"
            placeholder="Cari kata isyarat (contoh: Maaf, Makan, Terima kasih)..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-slate-800 border border-slate-700 text-slate-100 text-sm rounded-lg px-3 py-2 outline-none focus:border-blue-400"
          />
        </div>

        <div className="flex-1 overflow-y-auto p-4">
          {loading ? (
            <p className="text-center text-slate-400 text-sm py-10">
              Memuat katalog gestur...
            </p>
          ) : filtered.length === 0 ? (
            <p className="text-center text-slate-400 text-sm py-10">
              Data perbendaharaan gestur tidak tersedia.
            </p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {filtered.map((gesture) => (
                <div
                  key={gesture.id}
                  className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 flex flex-col gap-2"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white text-sm">
                      {gesture.name}
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300 border border-blue-400/30">
                      BISINDO
                    </span>
                  </div>
                  {gesture.video_filename ? (
                    <video
                      controls
                      preload="metadata"
                      className="w-full h-36 object-cover rounded-lg bg-black"
                      src={`/api/gesture-videos/${gesture.video_filename}`}
                    />
                  ) : (
                    <div className="h-20 rounded-lg bg-slate-900/70 border border-dashed border-slate-700 flex items-center justify-center text-xs text-slate-500">
                      Video panduan belum diunggah admin
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
