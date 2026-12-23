import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { ALLOWED_IMAGE_TYPES, MAX_UPLOAD_BYTES } from "../config";

interface PhotoPickerProps {
  file: File | null;
  error: string | null;
  disabled?: boolean;
  onSelect: (file: File | null, error: string | null) => void;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function validateImageFile(file: File): string | null {
  const isAllowedType = (ALLOWED_IMAGE_TYPES as readonly string[]).includes(
    file.type,
  );
  if (!isAllowedType) {
    return "Please choose a JPEG or PNG image.";
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return "Image is larger than 5 MB. Please choose a smaller photo.";
  }
  return null;
}

export function PhotoPicker({
  file,
  error,
  disabled = false,
  onSelect,
}: PhotoPickerProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = event.target.files?.[0] ?? null;
    if (!selected) {
      onSelect(null, null);
      return;
    }

    const validationError = validateImageFile(selected);
    if (validationError) {
      event.target.value = "";
      onSelect(null, validationError);
      return;
    }

    onSelect(selected, null);
  };

  const handleClear = () => {
    if (inputRef.current) {
      inputRef.current.value = "";
    }
    onSelect(null, null);
  };

  return (
    <div className="field">
      <label className="field__label" htmlFor="fault-photo">
        Photo of the fault <span className="field__required">*</span>
      </label>

      <p className="privacy-note">
        Privacy: Please do not photograph people&apos;s faces or vehicle number
        plates.
      </p>

      <input
        ref={inputRef}
        id="fault-photo"
        className="file-input"
        type="file"
        accept="image/jpeg,image/png"
        disabled={disabled}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? "fault-photo-error fault-photo-hint" : "fault-photo-hint"}
        onChange={handleFileChange}
      />

      <p id="fault-photo-hint" className="field__hint">
        JPEG or PNG only, maximum 5 MB.
      </p>

      {error && (
        <p id="fault-photo-error" className="field__error" role="alert">
          {error}
        </p>
      )}

      {previewUrl && file && (
        <div className="preview-card">
          <img
            className="preview-card__img"
            src={previewUrl}
            alt="Preview of the fault photo to upload"
          />
          <div className="preview-card__footer">
            <div className="preview-card__meta">
              <span className="preview-card__name">{file.name}</span>
              <span className="preview-card__size">
                {formatFileSize(file.size)}
              </span>
            </div>
            <button
              type="button"
              className="btn btn--secondary"
              disabled={disabled}
              onClick={handleClear}
            >
              Remove photo
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
