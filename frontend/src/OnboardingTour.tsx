import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowLeft, ArrowRight, CheckCircle2, Compass, SkipForward, X } from 'lucide-react';

export interface TourStep {
  id: string;
  title: string;
  description: string;
  target?: string;
  placement?: 'auto' | 'top' | 'bottom' | 'left' | 'right' | 'center';
  onEnter?: () => void;
  onLeave?: () => void;
}

interface Box {
  top: number;
  left: number;
  width: number;
  height: number;
}

const clamp = (value: number, min: number, max: number) => Math.max(min, Math.min(max, value));

export default function OnboardingTour({
  steps,
  onClose,
}: {
  steps: TourStep[];
  onClose: (result: 'completed' | 'skipped') => void;
}) {
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<Box | null>(null);
  const [viewport, setViewport] = useState(() => ({
    w: typeof window !== 'undefined' ? window.innerWidth : 1280,
    h: typeof window !== 'undefined' ? window.innerHeight : 800,
  }));
  const [tipSize, setTipSize] = useState({ width: 392, height: 260 });
  const stepsRef = useRef(steps);
  stepsRef.current = steps;
  const tipRef = useRef<HTMLDivElement | null>(null);
  const current = steps[index];

  const finish = (result: 'completed' | 'skipped') => onClose(result);
  const skipAll = () => finish('skipped');
  const next = () => {
    if (index >= steps.length - 1) {
      finish('completed');
      return;
    }
    setIndex((value) => value + 1);
  };
  const skipStep = () => {
    if (index >= steps.length - 1) {
      finish('completed');
      return;
    }
    setIndex((value) => value + 1);
  };
  const prev = () => setIndex((value) => Math.max(0, value - 1));

  const nextRef = useRef(next);
  nextRef.current = next;
  const prevRef = useRef(prev);
  prevRef.current = prev;
  const skipAllRef = useRef(skipAll);
  skipAllRef.current = skipAll;

  // Track target element and call step enter/leave hooks.
  useEffect(() => {
    const step = stepsRef.current[index];
    step?.onEnter?.();
    let cancelled = false;
    let scrolled = false;
    let intervalId = 0;
    const startedAt = Date.now();

    const readRect = () => {
      const selector = stepsRef.current[index]?.target;
      if (!selector) {
        setRect(null);
        return true;
      }
      const element = document.querySelector(selector) as HTMLElement | null;
      if (!element) {
        setRect(null);
        return false;
      }
      let raw = element.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      if (raw.width < 1 || raw.height < 1 || raw.right < 4 || raw.left > vw - 4 || raw.bottom < 4 || raw.top > vh - 4) {
        setRect(null);
        return false;
      }
      if (!scrolled && (raw.top < 6 || raw.bottom > vh - 6 || raw.left < 6 || raw.right > vw - 6)) {
        element.scrollIntoView({ block: 'center', inline: 'nearest' });
        raw = element.getBoundingClientRect();
        scrolled = true;
      }
      const nextBox = { top: raw.top, left: raw.left, width: raw.width, height: raw.height };
      setRect((previous) =>
        previous &&
        Math.abs(previous.top - nextBox.top) < 0.5 &&
        Math.abs(previous.left - nextBox.left) < 0.5 &&
        Math.abs(previous.width - nextBox.width) < 0.5 &&
        Math.abs(previous.height - nextBox.height) < 0.5
          ? previous
          : nextBox,
      );
      return true;
    };

    const syncViewport = () => {
      setViewport({ w: window.innerWidth, h: window.innerHeight });
      readRect();
    };

    readRect();
    intervalId = window.setInterval(() => {
      if (cancelled) return;
      const found = readRect();
      if (found && Date.now() - startedAt > 1500) {
        window.clearInterval(intervalId);
        intervalId = 0;
      }
    }, 110);
    window.addEventListener('resize', syncViewport);
    window.addEventListener('scroll', syncViewport, true);

    return () => {
      cancelled = true;
      if (intervalId) window.clearInterval(intervalId);
      window.removeEventListener('resize', syncViewport);
      window.removeEventListener('scroll', syncViewport, true);
      step?.onLeave?.();
    };
  }, [index]);

  // Keyboard: Esc skips the whole tutorial, arrows navigate.
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopImmediatePropagation();
        skipAllRef.current();
      } else if (event.key === 'ArrowRight') {
        const target = event.target as HTMLElement | null;
        if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        nextRef.current();
      } else if (event.key === 'ArrowLeft') {
        event.preventDefault();
        event.stopImmediatePropagation();
        prevRef.current();
      }
    };
    window.addEventListener('keydown', handler, true);
    return () => window.removeEventListener('keydown', handler, true);
  }, []);

  // Measure the tooltip so positioning can keep it inside the viewport.
  useLayoutEffect(() => {
    const element = tipRef.current;
    if (!element) return;
    const measured = element.getBoundingClientRect();
    setTipSize((previous) =>
      Math.abs(previous.width - measured.width) < 1 && Math.abs(previous.height - measured.height) < 1
        ? previous
        : { width: measured.width, height: measured.height },
    );
  });

  const tipWidth = Math.min(392, Math.max(260, viewport.w - 28));
  const spot = (() => {
    if (!rect) return null;
    const pad = 6;
    const left = Math.max(0, rect.left - pad);
    const top = Math.max(0, rect.top - pad);
    const right = Math.min(viewport.w, rect.left + rect.width + pad);
    const bottom = Math.min(viewport.h, rect.top + rect.height + pad);
    return {
      left,
      top,
      width: Math.max(0, right - left),
      height: Math.max(0, bottom - top),
      right,
      bottom,
    };
  })();

  const position = (() => {
    const margin = 14;
    const gap = 14;
    const height = tipSize.height;
    const centered = {
      left: clamp((viewport.w - tipWidth) / 2, margin, Math.max(margin, viewport.w - tipWidth - margin)),
      top: clamp((viewport.h - height) / 2, margin, Math.max(margin, viewport.h - height - margin)),
    };
    if (!spot) return centered;
    const preferred = current?.placement || 'auto';
    const big = spot.width > viewport.w * 0.55 || spot.height > viewport.h * 0.5;
    if (preferred === 'center') return centered;
    const tryPosition = (placement: string) => {
      if (placement === 'bottom') {
        if (viewport.h - spot.bottom < height + gap + 8) return null;
        return {
          left: clamp(spot.left + spot.width / 2 - tipWidth / 2, margin, viewport.w - tipWidth - margin),
          top: spot.bottom + gap,
        };
      }
      if (placement === 'top') {
        if (spot.top < height + gap + 8) return null;
        return {
          left: clamp(spot.left + spot.width / 2 - tipWidth / 2, margin, viewport.w - tipWidth - margin),
          top: spot.top - gap - height,
        };
      }
      if (placement === 'right') {
        if (viewport.w - spot.right < tipWidth + gap + 8) return null;
        return {
          left: spot.right + gap,
          top: clamp(spot.top + spot.height / 2 - height / 2, margin, viewport.h - height - margin),
        };
      }
      if (placement === 'left') {
        if (spot.left < tipWidth + gap + 8) return null;
        return {
          left: spot.left - gap - tipWidth,
          top: clamp(spot.top + spot.height / 2 - height / 2, margin, viewport.h - height - margin),
        };
      }
      return null;
    };
    if (preferred !== 'auto') {
      const chosen = tryPosition(preferred);
      if (chosen) return chosen;
    }
    const fallbackOrder = ['bottom', 'top', 'right', 'left'];
    for (const candidate of fallbackOrder) {
      const found = tryPosition(candidate);
      if (found) return found;
    }
    if (big) {
      return {
        left: clamp((viewport.w - tipWidth) / 2, margin, viewport.w - tipWidth - margin),
        top: clamp(viewport.h - height - margin, margin, viewport.h - height - margin),
      };
    }
    const bottomTop = spot.bottom + gap;
    const topTop = spot.top - gap - height;
    return {
      left: clamp(spot.left + spot.width / 2 - tipWidth / 2, margin, viewport.w - tipWidth - margin),
      top: clamp(
        viewport.h - bottomTop >= height + margin ? bottomTop : Math.max(margin, Math.min(topTop, viewport.h - height - margin)),
        margin,
        Math.max(margin, viewport.h - height - margin),
      ),
    };
  })();

  const isLast = index === steps.length - 1;
  const isFirst = index === 0;

  return (
    <div className="tour-root" role="dialog" aria-modal="true" aria-label="新手导览">
      {spot ? (
        <>
          <div className="tour-shade" style={{ left: 0, top: 0, width: '100%', height: spot.top }} />
          <div className="tour-shade" style={{ left: 0, top: spot.bottom, width: '100%', height: Math.max(0, viewport.h - spot.bottom) }} />
          <div className="tour-shade" style={{ left: 0, top: spot.top, width: spot.left, height: spot.height }} />
          <div className="tour-shade" style={{ left: spot.right, top: spot.top, width: Math.max(0, viewport.w - spot.right), height: spot.height }} />
          <motion.div
            className="tour-spotlight"
            layout
            initial={false}
            animate={{ left: spot.left, top: spot.top, width: spot.width, height: spot.height }}
            transition={{ type: 'spring', damping: 28, stiffness: 320 }}
          />
        </>
      ) : (
        <div className="tour-shade tour-shade-full" />
      )}

      <AnimatePresence mode="wait">
        <motion.div
          key={index}
          ref={tipRef}
          className="tour-tip"
          style={{ left: position.left, top: position.top, width: tipWidth }}
          initial={{ opacity: 0, y: 10, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: -6, scale: 0.98 }}
          transition={{ duration: 0.22 }}
        >
          <div className="tour-tip-top">
            <span className="tour-step-count">
              <Compass size={13} /> 新手导览 · {index + 1} / {steps.length}
            </span>
            <button className="icon-btn tiny tour-close" onClick={skipAll} aria-label="退出导览" title="跳过教学">
              <X size={15} />
            </button>
          </div>
          <div className="tour-tip-head">
            <span className="tour-tip-badge">
              {isLast ? <CheckCircle2 size={18} /> : <Compass size={18} />}
            </span>
            <h3>{current?.title || ''}</h3>
          </div>
          <p className="tour-tip-desc" style={{ whiteSpace: 'pre-line' }}>
            {current?.description || ''}
          </p>
          <div className="tour-progress">
            {steps.map((step, stepIndex) => (
              <span
                key={step.id}
                className={'tour-dot' + (stepIndex === index ? ' active' : stepIndex < index ? ' done' : '')}
              />
            ))}
          </div>
          <div className="tour-tip-foot">
            <div className="tour-tip-left">
              <button className="tour-link" onClick={skipAll}>
                跳过教学
              </button>
              {!isLast && (
                <button className="tour-link" onClick={skipStep}>
                  <SkipForward size={12} /> 跳过此步
                </button>
              )}
            </div>
            <div className="tour-tip-right">
              {!isFirst && (
                <button className="btn ghost sm" onClick={prev}>
                  <ArrowLeft size={14} /> 上一步
                </button>
              )}
              <button className="btn primary sm" onClick={next}>
                {isLast ? '完成导览' : isFirst ? '开始导览' : '下一步'}
                {!isLast && <ArrowRight size={14} />}
              </button>
            </div>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
