"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  FileImage,
  FileText,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { ACCEPTED_FILE_INPUT, MAX_FILE_SIZE_MB } from "@/lib/constants";
import { formatFileSize, validateUploadFile } from "@/lib/validation";

export interface SelectedUploadItem {
  id: string;
  file: File;
}

interface FileDropzoneProps {
  items: SelectedUploadItem[];
  onChange: (items: SelectedUploadItem[]) => void;
}

export function FileDropzone({ items, onChange }: FileDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [rejectionMessages, setRejectionMessages] = useState<string[]>([]);

  const previewUrls = useMemo(() => {
    const map = new Map<string, string>();
    for (const item of items) {
      if (item.file.type.startsWith("image/")) {
        map.set(item.id, URL.createObjectURL(item.file));
      }
    }
    return map;
  }, [items]);

  useEffect(() => {
    return () => {
      previewUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [previewUrls]);

  const addFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;

    const accepted: SelectedUploadItem[] = [];
    const errors: string[] = [];

    Array.from(fileList).forEach((file) => {
      const check = validateUploadFile(file);
      if (!check.valid) {
        errors.push(check.error || `Invalid file: ${file.name}`);
        return;
      }
      const duplicate = items.some(
        (existing) =>
          existing.file.name === file.name &&
          existing.file.size === file.size &&
          existing.file.lastModified === file.lastModified
      );
      if (duplicate) {
        errors.push(`"${file.name}" is already attached.`);
        return;
      }
      accepted.push({
        id: `${file.name}-${file.size}-${file.lastModified}-${Math.random()
          .toString(36)
          .slice(2, 8)}`,
        file,
      });
    });

    setRejectionMessages(errors);
    if (accepted.length > 0) {
      onChange([...items, ...accepted]);
    }
  };

  const handleRemove = (id: string) => {
    onChange(items.filter((item) => item.id !== id));
  };

  const totalBytes = items.reduce((sum, item) => sum + item.file.size, 0);

  return (
    <div className="space-y-4">
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        onDragEnter={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setDragActive(true);
        }}
        onDragOver={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setDragActive(true);
        }}
        onDragLeave={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setDragActive(false);
        }}
        onDrop={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setDragActive(false);
          addFiles(e.dataTransfer.files);
        }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition ${
          dragActive
            ? "border-[#00008F] bg-blue-50/70 dark:border-blue-400 dark:bg-blue-950/30"
            : "border-slate-300 bg-slate-50/70 hover:border-[#00008F]/60 hover:bg-blue-50/30 dark:border-slate-700 dark:bg-slate-900/50 dark:hover:border-blue-500/60 dark:hover:bg-slate-900"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED_FILE_INPUT}
          className="hidden"
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-blue-100/80 text-[#00008F] dark:bg-blue-950 dark:text-blue-400">
          <UploadCloud className="h-6 w-6" />
        </div>
        <p className="mt-3 text-sm font-semibold text-slate-900 dark:text-white">
          Drop damage photos or repair estimates here, or{" "}
          <span className="text-[#00008F] underline dark:text-blue-400">
            browse files
          </span>
        </p>
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          Accepted formats: <strong>PDF, JPG, JPEG, PNG</strong> · Up to{" "}
          {MAX_FILE_SIZE_MB} MB per file · Multiple files supported
        </p>
      </div>

      {rejectionMessages.length > 0 && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-3.5 text-xs text-[#D92027] dark:border-red-900/60 dark:bg-red-950/40 dark:text-red-300">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <ul className="space-y-1">
              {rejectionMessages.map((msg, idx) => (
                <li key={idx}>{msg}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {items.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
            <span>
              {items.length} file{items.length > 1 ? "s" : ""} ready to upload (
              {formatFileSize(totalBytes)} total)
            </span>
            <button
              type="button"
              onClick={() => onChange([])}
              className="font-semibold text-[#D92027] hover:underline dark:text-red-400"
            >
              Clear all
            </button>
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            {items.map((item) => {
              const previewUrl = previewUrls.get(item.id);
              const isPdf =
                item.file.type === "application/pdf" ||
                item.file.name.toLowerCase().endsWith(".pdf");

              return (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-2.5 dark:border-slate-700 dark:bg-slate-900"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    {previewUrl ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={previewUrl}
                        alt={item.file.name}
                        className="h-11 w-11 shrink-0 rounded-lg border border-slate-200 object-cover dark:border-slate-700"
                      />
                    ) : (
                      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-red-50 text-[#D92027] dark:bg-red-950/50 dark:text-red-400">
                        {isPdf ? (
                          <FileText className="h-5 w-5" />
                        ) : (
                          <FileImage className="h-5 w-5" />
                        )}
                      </div>
                    )}
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">
                        {item.file.name}
                      </p>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        {formatFileSize(item.file.size)} ·{" "}
                        {isPdf ? "PDF Document" : "Image Evidence"}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRemove(item.id)}
                    aria-label={`Remove ${item.file.name}`}
                    className="rounded-lg p-1.5 text-slate-400 transition hover:bg-red-50 hover:text-[#D92027] dark:hover:bg-red-950/40 dark:hover:text-red-400"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
