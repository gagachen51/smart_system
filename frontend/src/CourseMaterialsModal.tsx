import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  BookOpen,
  Download,
  Eye,
  FileText,
  FolderOpen,
  Loader2,
  X,
} from 'lucide-react';
import { api } from './api';
import Markdown from './Markdown';
import type { Course, CourseDocumentItem } from './types';

function fileSizeLabel(size?: number): string {
  if (!size) return '';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function docFormatLabel(doc: CourseDocumentItem): string {
  const fileName = doc.file_name || '';
  const dot = fileName.lastIndexOf('.');
  if (dot >= 0) return fileName.slice(dot + 1).toUpperCase();
  return (doc.doc_type || 'md').toUpperCase();
}

export default function CourseMaterialsModal({
  open,
  onClose,
  onToast,
  initialCourseId = null,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  initialCourseId?: number | null;
}) {
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [documents, setDocuments] = useState<CourseDocumentItem[]>([]);
  const [docLoading, setDocLoading] = useState(false);
  const [preview, setPreview] = useState<CourseDocumentItem | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  const loadCourses = async (preferId?: number | null) => {
    setLoading(true);
    try {
      const data = await api<{ courses: Course[] }>('/courses');
      const list = data.courses || [];
      setCourses(list);
      const wanted =
        preferId && list.some((item) => item.id === preferId)
          ? preferId
          : selectedId && list.some((item) => item.id === selectedId)
            ? selectedId
            : list[0]?.id ?? null;
      setSelectedId(wanted);
      if (wanted) await loadDocuments(wanted);
      else setDocuments([]);
    } catch (err: any) {
      onToast(err.message || '加载课程资料失败', true);
    } finally {
      setLoading(false);
    }
  };

  const loadDocuments = async (courseId: number) => {
    setDocLoading(true);
    setPreview(null);
    try {
      const data = await api<{ documents: CourseDocumentItem[] }>(`/courses/${courseId}/documents`);
      setDocuments(data.documents || []);
    } catch (err: any) {
      setDocuments([]);
      if (err?.status !== 403) onToast(err.message || '加载课程资料失败', true);
    } finally {
      setDocLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setPreview(null);
    loadCourses(initialCourseId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialCourseId]);

  const pickCourse = async (courseId: number) => {
    if (courseId === selectedId) return;
    setSelectedId(courseId);
    await loadDocuments(courseId);
  };

  const openPreview = async (doc: CourseDocumentItem) => {
    setPreviewLoading(true);
    try {
      const data = await api<CourseDocumentItem>(`/documents/${doc.id}`);
      setPreview(data);
    } catch (err: any) {
      onToast(err.message || '读取资料失败', true);
    } finally {
      setPreviewLoading(false);
    }
  };

  const selectedCourse = courses.find((item) => item.id === selectedId) || null;

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="modal-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
        >
          <motion.div
            className="modal-panel wide materials-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <FolderOpen size={20} /> 课程资料
                </h2>
                <p className="modal-sub">老师发布的课件、讲义与讲稿：可在线查看解析正文，也可下载原文件（Word / PDF / PPT / Excel 等）</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="materials-layout">
              <aside className="materials-side">
                <div className="teach-list-head">
                  <span>课程</span>
                  <em>{courses.length}</em>
                </div>
                {loading && courses.length === 0 ? (
                  <div className="empty-inline">加载中…</div>
                ) : courses.length === 0 ? (
                  <div className="empty-inline small">
                    还没有可查看的课程。请先在「我的课程库」输入老师给的邀请码，或直接加入公开课；加入后才能查看资料与作业。
                  </div>
                ) : (
                  <div className="teach-list">
                    {courses.map((course) => (
                      <button
                        key={course.id}
                        className={'teach-card' + (course.id === selectedId ? ' active' : '')}
                        onClick={() => void pickCourse(course.id)}
                      >
                        <strong>{course.name}</strong>
                        <small>
                          {course.code} · {course.term}
                        </small>
                      </button>
                    ))}
                  </div>
                )}
              </aside>

              <section className="materials-main">
                {!selectedCourse ? (
                  <div className="adm-empty">{loading ? '正在加载课程…' : '选择左侧课程查看资料'}</div>
                ) : (
                  <>
                    <div className="materials-head">
                      <div>
                        <h3>{selectedCourse.name}</h3>
                        <p>
                          {selectedCourse.code} · {selectedCourse.term} · 共 {documents.length} 份已发布资料
                        </p>
                      </div>
                      <span className="badge green">
                        <BookOpen size={12} /> 已发布
                      </span>
                    </div>

                    {docLoading ? (
                      <div className="empty-inline">
                        <Loader2 size={15} className="spin" /> 正在加载资料…
                      </div>
                    ) : documents.length === 0 ? (
                      <div className="empty-inline small">
                        这门课还没有已发布的资料。老师上传并发布课件后会出现在这里，也可以直接在对话里问。
                      </div>
                    ) : (
                      <div className="materials-docs">
                        {documents.map((doc) => (
                          <div key={doc.id} className="material-doc">
                            <div className="material-doc-icon">
                              <FileText size={17} />
                            </div>
                            <div className="material-doc-body">
                              <strong>{doc.title}</strong>
                              <small>
                                {docFormatLabel(doc)}
                                {doc.file_name ? ` · ${doc.file_name}` : ''} · {doc.char_count} 字
                                {doc.file_size ? ` · ${fileSizeLabel(doc.file_size)}` : ''}
                              </small>
                            </div>
                            <div className="material-doc-actions">
                              <button
                                className="btn ghost sm"
                                onClick={() => void openPreview(doc)}
                                disabled={previewLoading && preview?.id === doc.id}
                              >
                                {previewLoading && preview?.id === doc.id ? (
                                  <Loader2 size={13} className="spin" />
                                ) : (
                                  <Eye size={13} />
                                )}
                                查看
                              </button>
                              <a
                                className="btn primary sm material-download"
                                href={`/api/documents/${doc.id}/download`}
                                download
                              >
                                <Download size={13} /> {doc.has_file ? '下载课件' : '下载资料'}
                              </a>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {preview && (
                      <motion.div
                        className="material-preview"
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                      >
                        <div className="material-preview-head">
                          <div>
                            <strong>{preview.title}</strong>
                            <small>
                              解析正文 · {preview.char_count} 字
                              {preview.has_file
                                ? ` · 原文件 ${fileSizeLabel(preview.file_size)} 可下载`
                                : ' · 文本资料'}
                            </small>
                          </div>
                          <button className="icon-btn" onClick={() => setPreview(null)} aria-label="关闭预览">
                            <X size={15} />
                          </button>
                        </div>
                        <div className="material-preview-body">
                          <Markdown content={preview.content || '（暂无正文）'} />
                        </div>
                      </motion.div>
                    )}
                  </>
                )}
              </section>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
