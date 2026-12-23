import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, CircleHelp, FileImage, Link2, LoaderCircle, LockKeyhole, ScanLine, WandSparkles, X } from 'lucide-react'
import { useState, type DragEvent } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router-dom'
import { readiness, submit } from '../api'
import { ErrorNotice, Heading } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import type { AnalysisKind } from '../navigation'
import { tools } from '../navigation'
import { useWorkspace } from '../workspace'

const allowedImageTypes = ['image/png', 'image/jpeg', 'image/webp']
const notes = {
  text: ['SMS, messaging apps, and social posts', 'Rule-based indicators shown separately', 'Model confidence only when available'],
  email: ['Paste the subject and relevant body text', 'Redact names and account details before submitting', 'Email spam model uses subject and body text'],
  url: ['HTTP and HTTPS URLs or hostnames such as example.com', 'Structure inspected without opening the link', 'URL model explanations when available'],
  screenshot: ['Text and QR codes read without opening embedded links', 'Suspicious OCR regions highlighted in results'],
  claim: ['Submit a verifiable statement or a short excerpt', 'Evidence coverage depends on configured sources', 'Evidence assessments stay separate from scam scores'],
}

function imageSize(bytes: number) {
  if (bytes % (1024 * 1024) === 0) return bytes / (1024 * 1024) + ' MiB'
  if (bytes % 1024 === 0) return bytes / 1024 + ' KiB'
  return bytes.toLocaleString() + ' bytes'
}

export function AnalysisForm({ kind }: { kind: AnalysisKind }) {
  const tool = tools.find(item => item.kind === kind)!
  const navigate = useNavigate()
  const { save } = useWorkspace()
  const service = useQuery({ queryKey: ['readiness'], queryFn: readiness, retry: false, staleTime: 30_000,
    enabled: kind === 'screenshot' || kind === 'email' })
  const maxImageSize = service.data?.max_image_bytes
  const emailMode = service.data?.email_mode
  const { register, handleSubmit, setValue, setError, clearErrors, watch, formState: { errors } } = useForm<{ text: string; image: File | null }>({ defaultValues: { text: '', image: null } })
  const [dragged, setDragged] = useState(false)
  const image = watch('image')
  const value = watch('text')
  const maxLength = kind === 'url' ? 4096 : 12_000
  const analyze = useMutation({
    gcTime: 0,
    mutationFn: (payload: string | File) => submit(kind, payload),
    onSuccess: (analysis, payload) => {
      save({ analysis, image: typeof payload === 'string' ? undefined : payload })
      navigate('/results/' + encodeURIComponent(analysis.id))
    },
  })

  function imageError(file: File) {
    if (!allowedImageTypes.includes(file.type.toLowerCase()) || file.size < 1) {
      return 'Choose a nonempty PNG, JPEG, or WebP screenshot.'
    }
    if (maxImageSize !== undefined && file.size > maxImageSize) {
      return 'Choose a screenshot no larger than ' + imageSize(maxImageSize) + '.'
    }
  }

  function setImage(file?: File) {
    clearErrors('image')
    if (!file) return
    const message = imageError(file)
    if (message) {
      setValue('image', null)
      setError('image', { message })
      return
    }
    setValue('image', file)
  }

  function drop(event: DragEvent<HTMLLabelElement>) {
    event.preventDefault()
    setDragged(false)
    if (!analyze.isPending) setImage(event.dataTransfer.files[0])
  }

  const onSubmit = handleSubmit(({ text, image }) => {
    if (kind === 'screenshot' && !image) {
      setError('image', { message: 'Select a screenshot to analyze.' })
      return
    }
    const message = image && imageError(image)
    if (message) {
      setError('image', { message })
      return
    }
    analyze.mutate(image ?? text)
  })

  return <>
    <Heading kicker="ANALYSIS TOOLS" title={tool.label} description={tool.description} />
    <div className="form-layout">
      <Card className="analysis-panel">
        <div className="list-heading"><span className={'tool-icon ' + tool.color}><tool.icon size={21} /></span><div><h2>{tool.title}</h2><p>{kind === 'claim' ? 'Use a single claim for a more focused search.' : null}</p></div></div>
        {kind === 'email' && emailMode === 'sms_fallback' && <p role="status">Email model unavailable. The SMS spam model will be used for eligible text.</p>}
        {kind === 'email' && emailMode === 'rules_only' && <p role="status">Email and SMS models are unavailable. You can still check indicators and links.</p>}
        {kind === 'screenshot' && service.data?.ocr_status === 'unavailable' && <p role="status">English OCR is unavailable. You can still check QR codes.</p>}
        <form onSubmit={onSubmit} autoComplete="off" noValidate>
          {kind === 'screenshot' ?
            <div className="field-block">
              <label className={'upload-zone' + (dragged ? ' upload-dragged' : '')} htmlFor="screenshot" onDragOver={event => { event.preventDefault(); setDragged(true) }} onDragLeave={() => setDragged(false)} onDrop={drop}>
                <FileImage size={25} /><b>{image ? image.name : 'Choose or drop a screenshot'}</b><small>{image ? (image.size / 1024).toFixed(1) + ' KiB' : 'PNG, JPEG or WebP' + (maxImageSize !== undefined ? ' · Up to ' + imageSize(maxImageSize) : '')}</small>
                <input id="screenshot" type="file" className="sr-only" accept={allowedImageTypes.join(',')} onChange={event => { setImage(event.target.files?.[0]); event.target.value = '' }} disabled={analyze.isPending} aria-label="Screenshot" aria-invalid={!!errors.image} aria-describedby={errors.image ? 'input-error' : undefined} />
              </label>
              {image && <Button type="button" variant="ghost" onClick={() => setValue('image', null)} disabled={analyze.isPending}><X size={15} />Remove image</Button>}
            </div>
            : <div className="field-block">
              <div className="field-label"><label htmlFor="analysis-input">{tool.field}</label><Button type="button" variant="ghost" className="example-button" disabled={analyze.isPending} onClick={() => { setValue('text', tool.example); clearErrors('text') }}><WandSparkles size={15} />Use example</Button></div>
              {kind === 'url' ?
                <div className="url-input"><Link2 aria-hidden="true" size={18} /><input type="text" inputMode="url" id="analysis-input" placeholder={tool.placeholder} spellCheck={false} autoComplete="off" disabled={analyze.isPending} aria-invalid={!!errors.text} aria-describedby={errors.text ? 'input-error' : undefined} {...register('text', { validate: input => !!input.trim() || 'Enter a URL to scan.' })} /></div> :
                <textarea id="analysis-input" spellCheck={false} rows={8} placeholder={tool.placeholder} maxLength={maxLength} disabled={analyze.isPending} aria-invalid={!!errors.text} aria-describedby={errors.text ? 'input-error' : 'character-count'} {...register('text', { validate: input => input.trim().length >= 3 || 'Enter at least three characters to analyze.' })} />}
              {kind !== 'url' && <small id="character-count" className="character-count">{value.length.toLocaleString()} / {maxLength.toLocaleString()} characters</small>}
            </div>}
          {(errors.text || errors.image) && <div id="input-error"><ErrorNotice message={errors.text?.message ?? errors.image?.message ?? 'Review the input.'} /></div>}
          {analyze.isError && <ErrorNotice message={analyze.error.message} />}
          <div className="form-footer"><span><LockKeyhole size={15} /> Submitted content isn’t saved to browser history.</span><Button type="submit" disabled={analyze.isPending}>{analyze.isPending ? <><LoaderCircle size={16} className="spinner" />Analyzing…</> : <>Run analysis <ArrowRight size={16} /></>}</Button></div>
        </form>
      </Card>
      <aside className="analysis-aside">
        <Card><div className="list-heading"><span className="tool-icon purple"><ScanLine size={19} /></span><h3>What to expect</h3></div><ul className="check-list">{notes[kind].map(note => <li key={note}>{note}</li>)}</ul></Card>
        <Card className="subtle-panel"><div className="list-heading"><CircleHelp size={19} /><h3>Review the context</h3></div><p>{kind === 'claim' ? 'A claim may remain unresolved when sources are missing, incomplete, or conflicting.' : 'Risk estimates and indicators can help you decide what to verify. They can miss threats or flag benign content.'}</p><Link className="inline-link" to="/about">Read the methodology <ArrowRight size={14} /></Link></Card>
      </aside>
    </div>
  </>
}
