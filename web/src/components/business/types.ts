import type { JobMetadata, JobOptionsInput } from '@/api/types'

export interface ConvertFormValue {
  options: JobOptionsInput
  metadata: JobMetadata
}

export function defaultConvertForm(): ConvertFormValue {
  return {
    options: {
      engine: 'auto',
      dpi: 250,
      lang: 'zh',
      toc_depth: 2,
      allow_remote: false,
      chapter_split: 'auto',
      fixed_chapter_pages: 20,
      page_header_footer: 'auto',
      skip_pages: '',
      drop_pages: '',
      max_pages: 0,
      no_images: false,
      no_tables: false,
      formula: false,
    },
    metadata: {
      title: '',
      author: '',
      publisher: '',
      date: '',
      description: '',
    },
  }
}
