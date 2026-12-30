import { useState } from 'react'

import { Button } from '../../components/Button'
import { ChoiceField } from '../../components/ChoiceField'
import { Dialog } from '../../components/Dialog'
import { PasswordField, TextArea, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import type { BackupRequest } from '../../lib/backups'
import {
  destinationRequest,
  destinationsApi,
  EMPTY_DRAFT,
  type DestinationDraft,
  type DestinationKind,
} from '../../lib/destinations'

/** Cuenta cómo darse de alta en un servicio y qué escribir aquí. */
const MANUAL = '/manual-de-administracion.pdf'

const KINDS: Record<DestinationKind, { name: string; hint: string }> = {
  s3: { name: 'S3', hint: 'Backblaze B2, Cloudflare R2, Wasabi, IDrive e2 o un NAS con MinIO.' },
  sftp: { name: 'SFTP', hint: 'Una Hetzner Storage Box, un NAS de casa u otro ordenador.' },
}

/** Todos los campos, de los dos tipos: el fallo de cualquiera sale junto a él. */
const FIELDS = Object.keys(EMPTY_DRAFT)

/** Que el navegador no los rellene con lo que tenga guardado, ni los corrija (AC-407). */
const AS_TYPED = {
  autoComplete: 'off',
  autoCapitalize: 'none',
  autoCorrect: 'off',
  spellCheck: false,
} as const
const SECRET = { autoComplete: 'new-password', required: true } as const

interface ConnectButtonProps {
  /** Ya hay uno: el nuevo lo sustituye si funciona. */
  isChange: boolean
  /** Ya se está probando uno: hasta que termine, no se puede enviar otro. */
  isTesting: boolean
  onConnect: (request: BackupRequest) => void
}

/** «Conectar un destino», o «Cambiar»: abre el formulario, siempre vacío. */
export function ConnectButton({ isChange, isTesting, onConnect }: ConnectButtonProps) {
  const [isOpen, setOpen] = useState(false)
  const connected = (request: BackupRequest) => {
    setOpen(false)
    onConnect(request)
  }
  return (
    <>
      <Button
        look={isChange ? 'action' : 'second'}
        disabled={isTesting}
        onClick={() => setOpen(true)}
      >
        {isChange ? 'Cambiar' : 'Conectar un destino'}
      </Button>
      {isOpen && (
        <DestinationForm isChange={isChange} onConnect={connected} onClose={() => setOpen(false)} />
      )}
    </>
  )
}

interface DestinationFormProps {
  isChange: boolean
  onConnect: (request: BackupRequest) => void
  onClose: () => void
}

/** Los datos de acceso no vuelven nunca a la web: se escriben todos cada vez (SEC-R015). */
function DestinationForm({ isChange, onConnect, onClose }: DestinationFormProps) {
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  const field: Field = (name) => ({
    name,
    value: draft[name],
    onChange: (value: string) => setDraft((now) => ({ ...now, [name]: value })),
  })
  const title = isChange ? 'Cambiar el destino' : 'Conectar un destino'
  return (
    <Dialog title={title} onClose={onClose} isSticky>
      <Intro isChange={isChange} />
      <Form
        fields={FIELDS}
        onSubmit={async () => onConnect(await destinationsApi.connect(destinationRequest(draft)))}
      >
        {(isSending) => (
          <>
            <ChoiceField
              label="Tipo"
              hint="Con los dos, las copias van cifradas: allí nadie las puede leer."
              options={KINDS}
              value={draft.kind}
              onChange={(kind) => setDraft((now) => ({ ...now, kind }))}
            />
            {draft.kind === 's3' ? <S3Fields field={field} /> : <SftpFields field={field} />}
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Enviándolo…' : 'Guardar y probar'}
            </Button>
            <Button look="second" onClick={onClose}>
              Cancelar
            </Button>
          </>
        )}
      </Form>
    </Dialog>
  )
}

function Intro({ isChange }: { isChange: boolean }) {
  return (
    <>
      <p>
        Al guardarlo, se prueba escribiendo, leyendo y borrando un fichero allí.{' '}
        {isChange
          ? 'Si funciona, sustituye al de ahora, y lo que se subió a aquel se queda donde está.'
          : 'Si funciona, cada copia nueva se sube sola.'}
      </p>
      <p>
        Cómo darse de alta en Backblaze B2 o en una Hetzner Storage Box, y qué escribir aquí, lo
        cuenta el{' '}
        <a href={MANUAL} target="_blank" rel="noopener">
          manual de administración
        </a>
        .
      </p>
    </>
  )
}

/** Lo que une un campo a lo escrito: su nombre, su valor y qué hacer al cambiarlo. */
type Field = (name: Exclude<keyof DestinationDraft, 'kind'>) => {
  name: string
  value: string
  onChange: (value: string) => void
}

function S3Fields({ field }: { field: Field }) {
  return (
    <>
      <TextField
        label="Dirección del servicio"
        hint="Empieza por https://. Por ejemplo, https://s3.eu-central-003.backblazeb2.com"
        inputMode="url"
        required
        {...AS_TYPED}
        {...field('endpoint')}
      />
      <TextField
        label="Región"
        hint="Solo si el servicio la pide. Si no, déjala vacía."
        {...AS_TYPED}
        {...field('region')}
      />
      <TextField
        label="Bucket"
        hint="Créalo antes en el servicio: la aplicación no crea buckets."
        required
        {...AS_TYPED}
        {...field('bucket')}
      />
      <TextField
        label="Identificador de la clave"
        required
        {...AS_TYPED}
        {...field('access_key_id')}
      />
      <PasswordField label="Clave secreta" {...SECRET} {...field('secret_access_key')} />
    </>
  )
}

function SftpFields({ field }: { field: Field }) {
  return (
    <>
      <TextField
        label="Servidor"
        hint="Su nombre o su IP, sin usuario. Por ejemplo, u123456.your-storagebox.de"
        required
        {...AS_TYPED}
        {...field('host')}
      />
      <TextField
        label="Puerto"
        hint="Si se deja vacío, el 22. Una Storage Box usa el 23."
        inputMode="numeric"
        {...AS_TYPED}
        {...field('port')}
      />
      <TextField label="Usuario" required {...AS_TYPED} {...field('user')} />
      <PasswordField label="Contraseña" {...SECRET} {...field('password')} />
      <TextField
        label="Carpeta"
        hint="Dentro de la del usuario. Si se deja vacía, en la suya."
        {...AS_TYPED}
        {...field('folder')}
      />
      <TextArea
        label="Huella del servidor"
        hint="Lo que imprime ssh-keyscan para ese servidor y ese puerto. Así nadie puede hacerse pasar por él."
        required
        {...AS_TYPED}
        {...field('host_key')}
      />
    </>
  )
}
