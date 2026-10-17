import { useEffect, useState } from 'react';

import {
  Activity,
  Camera,
  Check,
  ChevronDown,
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
import { useCameras } from '../state/CameraContext';
import type { Drawing } from '../types';

type Tool = 'select' | 'zone' | 'line';

const demoImage =
  'https://images.unsplash.com/photo-1497366754035-f200968a6e72?auto=format&fit=crop&w=1400&q=85';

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
  const [reference, setReference] = useState(demoImage);
  const [notice, setNotice] = useState('');

  const camera = cameras.find((item) => item.camera_id === cameraId);

  useEffect(() => {
    if (cameraId) {
      setSearchParams({ camera: cameraId }, { replace: true });
    }
  }, [cameraId, setSearchParams]);

  useEffect(() => {
    try {
      const stored = localStorage.getItem(
        `visionops-drawings-${cameraId}`,
      );

      setDrawings(stored ? JSON.parse(stored) : []);
    } catch {
      setDrawings([]);
    }

    setDraft([]);
    setSaved(false);
  }, [cameraId]);

  function canvasClick(
    event: React.MouseEvent<HTMLDivElement>,
  ) {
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
    if (draft.length < 2) {
      setNotice('Add at least two points before finishing.');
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
    setNotice('Shape added to the canvas.');
  }

  function saveDrawing() {
    localStorage.setItem(
      `visionops-drawings-${cameraId}`,
      JSON.stringify(drawings),
    );

    setSaved(true);
    setNotice('Draft saved in this browser.');
  }

  function clearAll() {
    setDrawings([]);
    setDraft([]);
    setSaved(false);

    localStorage.removeItem(
      `visionops-drawings-${cameraId}`,
    );

    setNotice('Canvas cleared.');
  }

  function uploadImage(file?: File) {
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setNotice('Please choose an image file.');
      return;
    }

    setReference(URL.createObjectURL(file));
    setDraft([]);
    setDrawings([]);
    setSaved(false);
    setNotice('Reference image loaded.');
  }

  return (
    <div>
      <div className="page-heading">
        <div>
          <div className="eyebrow">CAMERA CONFIGURATION</div>
          <h1>Zone &amp; Line Editor</h1>
          <p>
            Draw monitoring areas and crossing lines over a
            reference image.
          </p>
        </div>

        <button className="primary-button" onClick={saveDrawing}>
          <Save size={17} />
          {saved ? 'Saved' : 'Save draft'}
        </button>
      </div>

      <div className="editor-toolbar">
        <div className="editor-camera-select">
          <Camera size={17} />

          <select
            value={cameraId}
            onChange={(event) => {
              setCameraId(event.target.value);
              setReference(demoImage);
            }}
          >
            {cameras.map((item) => (
              <option value={item.id} key={item.id}>
                {item.name}
              </option>
            ))}
          </select>

          <ChevronDown size={15} />
        </div>

        <div className="tool-switch">
          <button
            className={tool === 'select' ? 'active' : ''}
            onClick={() => setTool('select')}
          >
            <MousePointer2 size={16} />
            Select
          </button>

          <button
            className={tool === 'zone' ? 'active' : ''}
            onClick={() => setTool('zone')}
          >
            <Square size={16} />
            Zone
          </button>

          <button
            className={tool === 'line' ? 'active' : ''}
            onClick={() => setTool('line')}
          >
            <Spline size={16} />
            Line
          </button>
        </div>

        <button
          className="tool-icon-button"
          onClick={() => setDraft((points) => points.slice(0, -1))}
          title="Undo last point"
        >
          <RotateCcw size={16} />
        </button>

        <button
          className="tool-icon-button"
          onClick={clearAll}
          title="Clear canvas"
        >
          <Eraser size={16} />
        </button>
      </div>

      <div className="editor-layout">
        <section className="canvas-panel">
          <div className="canvas-panel-head">
            <div>
              <span className="live-indicator" />
              REFERENCE CANVAS / {camera?.name || 'No camera'}
            </div>

            <label className="upload-image-button">
              <ImagePlus size={15} />
              Upload image

              <input
                type="file"
                accept="image/*"
                hidden
                onChange={(event) =>
                  uploadImage(event.target.files?.[0])
                }
              />
            </label>
          </div>

          <div
            className="drawing-canvas"
            onClick={canvasClick}
            style={{
              backgroundImage: `url("${reference}")`,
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

            {drawings.length === 0 && draft.length === 0 && (
              <div className="canvas-empty-hint">
                <MousePointer2 size={23} />
                <b>Start defining your monitoring area</b>
                <span>
                  Select Zone or Line, then click on the image
                  to add points.
                </span>
              </div>
            )}

            <div className="canvas-coordinates">
              {tool.toUpperCase()} DRAW MODE · {drawings.length} SHAPES
            </div>
          </div>

          <div className="canvas-footer">
            <span>Click to add points · Finish shape to complete</span>
            <span>Reference preview · Demo</span>
          </div>

          {notice && (
            <div className={`editor-notice ${saved ? 'success' : ''}`}>
              {saved && <Check size={15} />}
              {notice}
            </div>
          )}
        </section>

        <aside className="editor-settings">
          <div className="settings-title">
            <div>
              <h3>Drawing properties</h3>
              <p>Configure the selected tool</p>
            </div>

            <Activity size={19} />
          </div>

          <label className="settings-label">Shape type</label>

          <div className="shape-choice">
            <button
              className={tool === 'zone' ? 'selected' : ''}
              onClick={() => setTool('zone')}
            >
              <Square size={16} />
              Zone
            </button>

            <button
              className={tool === 'line' ? 'selected' : ''}
              onClick={() => setTool('line')}
            >
              <Spline size={16} />
              Line
            </button>
          </div>

          <label className="settings-label" htmlFor="shape-label">
            Label
          </label>

          <input
            className="settings-input"
            id="shape-label"
            value={label}
            onChange={(event) => setLabel(event.target.value)}
            placeholder="e.g. Entrance zone"
          />

          <div className="points-row">
            <span>Current points</span>
            <b>{draft.length}</b>
          </div>

          <button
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

            <button onClick={clearAll} aria-label="Delete all shapes">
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
                  onClick={() => {
                    setDrawings((items) =>
                      items.filter((item) => item.id !== drawing.id),
                    );
                    setSaved(false);
                  }}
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
        </aside>
      </div>
    </div>
  );
}