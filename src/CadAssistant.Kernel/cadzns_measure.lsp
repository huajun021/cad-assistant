;;; cadzns_measure.lsp — CAD智能助手内核测量辅助
;;; 输入: %TEMP%/cadzns/measure_in.txt  (每行一个句柄)
;;; 输出: %TEMP%/cadzns/measure_out.txt (句柄|曲线长度 或 句柄|)

(defun _cadzns_len1 (e / obj r)
  (setq r (vl-catch-all-apply
            (function (lambda ()
              (setq obj (vlax-ename->vla-object e))
              (vlax-curve-getDistAtParam obj (vlax-curve-getEndParam obj))))))
  (if (vl-catch-all-error-p r) "" (rtos r 2 4)))

(defun c:CADZNS_MEASURE ( / fpath opath f o line h e len )
  (setq fpath (strcat (getenv "TEMP") "/cadzns/measure_in.txt"))
  (setq opath (strcat (getenv "TEMP") "/cadzns/measure_out.txt"))
  (setq f (open fpath "r"))
  (setq o (open opath "w"))
  (if (and f o)
    (progn
      (while (setq line (read-line f))
        (setq h (vl-string-trim " \t\r" line))
        (if (/= h "")
          (progn
            (setq e (handent h))
            (setq len (if e (_cadzns_len1 e) ""))
            (write-line (strcat h "|" len) o))))
      (close f)
      (close o)))
  (princ))

;;; ---- 给排水原生对象属性导出（entget 中 COM 读不到的字段）----
;;; 输出: %TEMP%/cadzns/plumb_attrs.txt
;;;   P|handle|301(DNType)|141(壁厚)
;;;   V|handle|301(系统)|2(块名)|140|141
;;;   E|handle|300(类别)|2(块名)|140|280
(defun _cadzns_ps (v)
  (cond ((= v nil) "")
        ((numberp v) (rtos v 2 4))
        ((= (type v) 'STR) v)
        (T "")))

(defun c:CADZNS_PLUMB_DUMP ( / tmp o ss i e d h typ)
  (setq tmp (strcat (vl-string-right-trim "/\\" (getenv "TEMP")) "/cadzns/plumb_attrs.txt"))
  (setq o (open tmp "w"))
  (if o
    (progn
      (setq ss (ssget "_X" '((0 . "TCH_PIPE,TCH_PIPEVALVE,TCH_EQUIPMENT"))))
      (setq i 0)
      (repeat (if ss (sslength ss) 0)
        (setq e (ssname ss i) i (1+ i) d (entget e) typ (cdr (assoc 0 d)) h (cdr (assoc 5 d)))
        (cond
          ((= typ "TCH_PIPE")
            (write-line (strcat "P|" h "|" (_cadzns_ps (cdr (assoc 301 d))) "|" (_cadzns_ps (cdr (assoc 141 d)))) o))
          ((= typ "TCH_PIPEVALVE")
            (write-line (strcat "V|" h "|" (_cadzns_ps (cdr (assoc 301 d))) "|" (_cadzns_ps (cdr (assoc 2 d))) "|" (_cadzns_ps (cdr (assoc 140 d))) "|" (_cadzns_ps (cdr (assoc 141 d)))) o))
          ((= typ "TCH_EQUIPMENT")
            (write-line (strcat "E|" h "|" (_cadzns_ps (cdr (assoc 300 d))) "|" (_cadzns_ps (cdr (assoc 2 d))) "|" (_cadzns_ps (cdr (assoc 140 d))) "|" (_cadzns_ps (cdr (assoc 280 d)))) o))))
      (close o)))
  (princ))
