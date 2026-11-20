import {
  useEffect,
  useState,
  type MouseEvent,
} from 'react';

import {
  Activity,
  Camera,
  Check,
  CircleHelp,
  Eraser,
  ImagePlus,
  MousePointer2,
  RotateCcw,
  Save,
  Square,
  Spline,
  Trash2,
} from 'lucide-react';

import { useSearchParams } from 'react-router-dom';
import { Card, Field, LoadingState, PageHeader } from '../components/ui';
import {
  deleteResource,
  fetchLines,
  fetchReferenceImage,
  fetchZones,
  postJson,
  putJson,
  type Geometry,
  type LineRecord,
  type ZoneRecord,
} from '../Services/api';
import { useCameras } from '../state/CameraContext';
import type { Drawing } from '../types';

type Tool = 'select' | 'zone' | 'line';

const fallbackImageSize = { width: 1920, height: 1080 };

type ImageSize = { width: number; height: number };

function geometryToPoints(
  geometry: Geometry | null | undefined,
  imageSize: ImageSize,
): Drawing['points'] {
  const points: Drawing['points'] = [];
  const usesPixels = Boolean(geometry?.type);

  for (const entry of geometry?.points ?? []) {
    if (Array.isArray(entry) && entry.length >= 2) {
      const [x, y] = entry;

      if (Number.isFinite(x) && Number.isFinite(y)) {
        points.push({
          x: Number((usesPixels ? (x / imageSize.width) * 100 : x).toFixed(2)),
          y: Number((usesPixels ? (y / imageSize.height) * 100 : y).toFixed(2)),
        });
      }
    }
  }

  return points;
}

function pointsToGeometry(
  points: Drawing['points'],
  drawingType: Drawing['type'],
  imageSize: ImageSize,
): Geometry {
  const pixelPoints = points.map(
    ({ x, y }) =>
      [
        Number(((x / 100) * imageSize.width).toFixed(2)),
        Number(((y / 100) * imageSize.height).toFixed(2)),
      ] as [number, number],
  );

  if (drawingType === 'Line') {
    return {
      type: 'line',
      points: pixelPoints.slice(0, 2),
      direction: 'both',
      thickness_px: 4,
    };
  }

  return {
    type: 'polygon',
    points: pixelPoints,
  };
}

function zoneToDrawing(zone: ZoneRecord, imageSize: ImageSize): Drawing | null {
  const points = geometryToPoints(zone.geometry, imageSize);

  if (points.length === 0) return null;

  return {
    id: `zone-${zone.zone_id}`,
    remoteId: zone.zone_id,
    type: 'Zone',
    points,
    label: zone.name,
  };
}

function lineToDrawing(line: LineRecord, imageSize: ImageSize): Drawing | null {
  const points = geometryToPoints(line.geometry, imageSize);

  if (points.length === 0) return null;

  return {
    id: `line-${line.line_id}`,
    remoteId: line.line_id,
    type: 'Line',
    points,
    label: line.name,
  };
}

function isDrawing(value: Drawing | null): value is Drawing {
  return value !== null;
}

export default function ZoneEditor() {
  const { cameras } = useCameras();

  const [searchParams, setSearchParams] = useSearchParams();

  const [cameraId, setCameraId] = useState(
    searchParams.get('camera') || cameras[0]?.camera_id || '',
  );

  const [tool, setTool] = useState<Tool>('zone');

  const [drawings, setDrawings] = useState<Drawing[]>([]);
  const [draft, setDraft] = useState<
    { x: number; y: number }[]
  >([]);

  const [label, setLabel] = useState('Monitoring zone');
  const [saved, setSaved] = useState(false);
  const [reference, setReference] = useState<string | null>(null);
  const [imageSize, setImageSize] = useState<ImageSize>(fallbackImageSize);
  const [notice, setNotice] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  const camera = cameras.find((item) => item.camera_id === cameraId);

  useEffect(() => {
    if (cameras.length === 0) {
      setDrawings([]);
      return;
    }

    if (
      !cameraId ||
      !cameras.some((item) => item.camera_id === cameraId)
    ) {
      setCameraId(cameras[0].camera_id);
    }
  }, [cameras, cameraId]);

  useEffect(() => {
    if (cameraId) {
      setSearchParams({ camera: cameraId }, { replace: true });
    }
  }, [cameraId, setSearchParams]);

  useEffect(() => {
    if (!reference) return;

    const image = new Image();
    image.onload = () => {
      if (image.naturalWidth > 0 && image.naturalHeight > 0) {
        setImageSize((current) =>
          current.width === image.naturalWidth &&
          current.height === image.naturalHeight
            ? current
            : { width: image.naturalWidth, height: image.naturalHeight },
        );
      }
    };
    image.src = reference;

    return () => {
      image.onload = null;
    };
  }, [reference]);

  useEffect(() => {
    if (!cameraId) return;

    let cancelled = false;
    let objectUrl: string | null = null;

    setDraft([]);
    setSaved(false);
    setNotice('');
    setIsLoading(true);

    async function load() {
      try {
        const [zones, lines] = await Promise.all([
          fetchZones(),
          fetchLines(),
        ]);

        if (cancelled) return;

        setDrawings([
          ...zones
            .filter((zone) => zone.camera_id === cameraId)
            .map((zone) => zoneToDrawing(zone, imageSize))
            .filter(isDrawing),
          ...lines
            .filter((line) => line.camera_id === cameraId)
            .map((line) => lineToDrawing(line, imageSize))
            .filter(isDrawing),
        ]);
      } catch (error) {
        if (!cancelled) {
          setNotice(
            error instanceof Error
              ? error.message
              : 'Could not load zones and lines.',
          );
        }
      } finally {
        if (!cancelled) {
          setIsLoading(false);
        }
      }

      const selected = cameras.find(
        (item) => item.camera_id === cameraId,
      );

      if (selected?.reference_image) {
        try {
          const url = await fetchReferenceImage(cameraId);

          if (cancelled) {
            URL.revokeObjectURL(url);
            return;
          }

          objectUrl = url;
          setReference(url);
        } catch {
          if (!cancelled) {
            setReference(null);
          }
        }
      } else if (!cancelled) {
        setReference(null);
      }
    }

    void load();

    return () => {
      cancelled = true;

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl);
      }
    };
  }, [cameraId, cameras, imageSize]);

  function canvasClick(event: MouseEvent<HTMLDivElement>) {
    if (tool === 'select') return;

    const rect = event.currentTarget.getBoundingClientRect();

    const point = {
      x: Math.max(
        0,
        Math.min(
          100,
          ((event.clientX - rect.left) / rect.width) * 100,
        ),
      ),
      y: Math.max(
        0,
        Math.min(
          100,
          ((event.clientY - rect.top) / rect.height) * 100,
        ),
      ),
    };

    setDraft((points) => [...points, point]);
    setSaved(false);
    setNotice('');
  }

  function finishDrawing() {
    if (tool === 'zone' && draft.length < 3) {
      setNotice('A zone needs at least three points.');
      return;
    }

    if (tool === 'line' && draft.length !== 2) {
      setNotice('A line needs exactly two points.');
      return;
    }

    const newDrawing: Drawing = {
      id: crypto.randomUUID(),
      type: tool === 'zone' ? 'Zone' : 'Line',
      points: draft,
      label: label.trim() || `Shape ${drawings.length + 1}`,
    };

    setDrawings((items) => [...items, newDrawing]);
    setDraft([]);
    setSaved(false);
    setNotice('Shape added. Save to send it to the server.');
  }

  async function persistDrawing(
    drawing: Drawing,
  ): Promise<Drawing> {
    const body = {
      name: drawing.label,
      geometry: pointsToGeometry(drawing.points, drawing.type, imageSize),
      rule_type:
        drawing.type === 'Zone' ? 'zone_entry' : 'line_crossing',
    };

    if (drawing.type === 'Zone') {
      if (drawing.remoteId) {
        const updated = await putJson<ZoneRecord>(
          `/zones/${drawing.remoteId}`,
          body,
        );

        return { ...drawing, remoteId: updated.zone_id };
      }

      const created = await postJson<ZoneRecord>('/zones', {
        ...body,
        camera_id: cameraId,
        enabled: true,
      });

      return { ...drawing, remoteId: created.zone_id };
    }

    if (drawing.remoteId) {
      const updated = await putJson<LineRecord>(
        `/lines/${drawing.remoteId}`,
        body,
      );

      return { ...drawing, remoteId: updated.line_id };
    }

    const created = await postJson<LineRecord>('/lines', {
      ...body,
      camera_id: cameraId,
      enabled: true,
    });

    return { ...drawing, remoteId: created.line_id };
  }

  async function saveDrawing() {
    if (!cameraId) {
      setNotice('Select a camera before saving.');
      return;
    }

    setIsSaving(true);
    setSaved(false);

    try {
      const persisted: Drawing[] = [];

      for (const drawing of drawings) {
        persisted.push(await persistDrawing(drawing));
      }

      setDrawings(persisted);
      setSaved(true);
      setNotice('Zones and lines saved to the server.');
    } catch (error) {
      setNotice(
        error instanceof Error
          ? error.message
          : 'Could not save the shapes.',
      );
    } finally {
      setIsSaving(false);
    }
  }

  async function removeDrawing(drawing: Drawing) {
    try {
      if (drawing.remoteId) {
        await deleteResource(
          drawing.type === 'Zone'
            ? `/zones/${drawing.remoteId}`
            : `/lines/${drawing.remoteId}`,
        );
      }

      setDrawings((items) =>
        items.filter((item) => item.id !== drawing.id),
      );
      setSaved(false);
      setNotice('Shape removed.');
    } catch (error) {
      setNotice(
        error instanceof Error
          ? error.message
          : 'Could not delete the shape.',
      );
    }
  }

  async function clearAll() {
    if (drawings.length === 0) return;

    const confirmed = window.confirm(
      'Delete every zone and line for this camera?',
    );

    if (!confirmed) return;

    try {
      for (const drawing of drawings) {
        if (drawing.remoteId) {
          await deleteResource(
            drawing.type === 'Zone'
              ? `/zones/${drawing.remoteId}`
              : `/lines/${drawing.remoteId}`,
          );
        }
      }

      setDrawings([]);
      setDraft([]);
      setSaved(false);
      setNotice('Canvas cleared.');
    } catch (error) {
      setNotice(
        error instanceof Error
          ? error.message
          : 'Could not clear the shapes.',
      );
    }
  }

  function uploadImage(file?: File) {
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setNotice('Please choose an image file.');
      return;
    }

    setReference(URL.createObjectURL(file));
    setNotice('Preview updated. Saved zones still use the server image.');
  }

  const hasReference = Boolean(reference);

  return (
    <div>
      <PageHeader
        eyebrow="CAMERA CONFIGURATION"
        title="Zone & Line Editor"
        subtitle="Draw monitoring areas and crossing lines over a reference image."
        actions={
          <button
            type="button"
            className="button primary"
            onClick={() => void saveDrawing()}
            disabled={isSaving || !cameraId}
          >
            <Save size={17} />
            {isSaving
              ? 'Saving...'
              : saved
                ? 'Saved'
                : 'Save to server'}
          </button>
        }
      />

      <div className="editor-toolbar">
        <Field label="Camera" htmlFor="editor-camera">
          <div className="editor-select">
            <Camera size={17} />

            <select
              id="editor-camera"
              className="select"
              value={cameraId}
              onChange={(event) => setCameraId(event.target.value)}
            >
              {cameras.length === 0 && (
                <option value="">No cameras configured</option>
              )}

              {cameras.map((item) => (
                <option value={item.camera_id} key={item.camera_id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
        </Field>

        <div
          className="tool-switch"
          role="group"
          aria-label="Drawing tool"
        >
          <button
            type="button"
            className={`tool-button${tool === 'select' ? ' active' : ''}`}
            onClick={() => setTool('select')}
          >
            <MousePointer2 size={16} />
            Select
          </button>

          <button
            type="button"
            className={`tool-button${tool === 'zone' ? ' active' : ''}`}
            onClick={() => setTool('zone')}
          >
            <Square size={16} />
            Zone
          </button>

          <button
            type="button"
            className={`tool-button${tool === 'line' ? ' active' : ''}`}
            onClick={() => setTool('line')}
          >
            <Spline size={16} />
            Line
          </button>
        </div>

        <button
          type="button"
          className="button icon-only"
          onClick={() =>
            setDraft((points) => points.slice(0, -1))
          }
          title="Undo last point"
          aria-label="Undo last point"
        >
          <RotateCcw size={16} />
        </button>

        <button
          type="button"
          className="button icon-only"
          onClick={() => void clearAll()}
          title="Clear canvas"
          aria-label="Clear canvas"
        >
          <Eraser size={16} />
        </button>
      </div>

      <div className="editor-layout">
        <Card
          className="canvas-panel"
          title="Reference canvas"
          subtitle={camera?.name || 'No camera'}
          actions={
            <label
              htmlFor="reference-image"
              className="upload-button"
            >
              <ImagePlus size={15} />
              Upload image

              <input
                id="reference-image"
                type="file"
                accept="image/*"
                hidden
                onChange={(event) =>
                  uploadImage(event.target.files?.[0])
                }
              />
            </label>
          }
          flush
        >
          <div
            className="drawing-canvas"
            onClick={canvasClick}
            style={{
              backgroundImage: reference
                ? `url("${reference}")`
                : undefined,
            }}
          >
            <div className="canvas-grid" />

            <svg
              className="drawing-layer"
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
            >
              {drawings.map((drawing) => (
                <g key={drawing.id}>
                  {drawing.type === 'Zone' ? (
                    <polygon
                      points={drawing.points
                        .map((point) => `${point.x},${point.y}`)
                        .join(' ')}
                      className="zone-polygon"
                    />
                  ) : (
                    <polyline
                      points={drawing.points
                        .map((point) => `${point.x},${point.y}`)
                        .join(' ')}
                      className="line-polyline"
                    />
                  )}

                  <text
                    x={drawing.points[0].x + 1}
                    y={drawing.points[0].y - 2}
                    className="drawing-label"
                  >
                    {drawing.label}
                  </text>
                </g>
              ))}

              {draft.length > 0 && (
                <>
                  <polyline
                    points={draft
                      .map((point) => `${point.x},${point.y}`)
                      .join(' ')}
                    className={
                      tool === 'zone' ? 'draft-zone' : 'draft-line'
                    }
                  />

                  {draft.map((point, index) => (
                    <circle
                      key={index}
                      cx={point.x}
                      cy={point.y}
                      r=".65"
                      className="draft-point"
                    />
                  ))}
                </>
              )}
            </svg>

            {isLoading ? (
              <div className="canvas-empty-hint">
                <LoadingState label="Loading saved shapes..." />
              </div>
            ) : drawings.length === 0 && draft.length === 0 ? (
              <div className="canvas-empty-hint">
                {hasReference ? (
                  <MousePointer2 size={23} />
                ) : (
                  <ImagePlus size={23} />
                )}

                <b>
                  {hasReference
                    ? 'Start defining your monitoring area'
                    : 'Add a reference image'}
                </b>

                <span>
                  {hasReference
                    ? 'Select Zone or Line, then click on the image to add points.'
                    : 'Upload an image or configure one for this camera, then click to add points.'}
                </span>
              </div>
            ) : null}

            <div className="canvas-coordinates">
              {tool.toUpperCase()} DRAW MODE · {drawings.length}{' '}
              SHAPES
            </div>
          </div>

          <div className="canvas-footer">
            <span>
              Click to add points · Finish shape to complete
            </span>
            <span>
              {isLoading ? 'Loading saved shapes...' : 'Reference preview'}
            </span>
          </div>

          {notice && (
            <div
              className={`editor-notice ${saved ? 'success' : ''}`}
            >
              {saved && <Check size={15} />}
              {notice}
            </div>
          )}
        </Card>

        <Card
          className="drawing-properties"
          title="Drawing properties"
          subtitle="Configure the selected tool"
          actions={<Activity size={19} />}
        >
          <div className="shape-choice">
            <button
              type="button"
              className={`shape-button${tool === 'zone' ? ' selected' : ''}`}
              onClick={() => setTool('zone')}
            >
              <Square size={16} />
              Zone
            </button>

            <button
              type="button"
              className={`shape-button${tool === 'line' ? ' selected' : ''}`}
              onClick={() => setTool('line')}
            >
              <Spline size={16} />
              Line
            </button>
          </div>

          <Field label="Label" htmlFor="shape-label">
            <input
              className="input"
              id="shape-label"
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              placeholder="e.g. Entrance zone"
            />
          </Field>

          <div className="points-row">
            <span>Current points</span>
            <b>{draft.length}</b>
          </div>

          <button
            type="button"
            className="finish-button"
            onClick={finishDrawing}
          >
            <Check size={16} />
            Finish {tool === 'zone' ? 'zone' : 'line'}
          </button>

          <div className="settings-divider" />

          <div className="drawings-header">
            <div>
              <h3>Canvas objects</h3>
              <p>{drawings.length} shapes</p>
            </div>

            <button
              type="button"
              className="button icon-only"
              onClick={() => void clearAll()}
              aria-label="Delete all shapes"
            >
              <Trash2 size={15} />
            </button>
          </div>

          <div className="drawing-list">
            {drawings.map((drawing) => (
              <div className="drawing-item" key={drawing.id}>
                <div>
                  <b>{drawing.label}</b>
                  <small>
                    {drawing.type} · {drawing.points.length} points
                  </small>
                </div>

                <button
                  type="button"
                  className="button icon-only"
                  onClick={() => void removeDrawing(drawing)}
                  aria-label={`Delete ${drawing.label}`}
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}

            {drawings.length === 0 && (
              <div className="no-drawings">
                No shapes yet. Draw a zone or line on the canvas.
              </div>
            )}
          </div>

          <div className="settings-tip">
            <CircleHelp size={16} />
            <p>
              <b>Tip</b>
              <br />
              Add at least two points, then finish the shape.
              Use additional points to make polygon zones.
            </p>
          </div>
        </Card>
      </div>
    </div>
  );
}
