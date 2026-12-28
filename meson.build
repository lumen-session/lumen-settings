project('lumen-settings', version: '3.7', license: 'GPL-2.0-or-later', meson_version: '>= 0.62')

# Every part of Lumen installs into the same places: programs in bindir,
# Python modules in share/lumen-wm. That is the contract between repositories.
prefix = get_option('prefix')
bindir = prefix / get_option('bindir')
datadir = get_option('datadir')
pkgdatadir = datadir / 'lumen-wm'

conf = configuration_data()
conf.set('domain', meson.project_name())
conf.set('localedir', prefix / get_option('localedir'))
conf.set('themedir', prefix / datadir / 'themes')
conf.set('pkgdatadir', prefix / pkgdatadir)
conf.set('bindir', bindir)
conf.set('sysconfdir', prefix / get_option('sysconfdir'))

foreach m : ['lumen_ui', 'lumen_pages', 'lumen_pages_look', 'lumen_pages_wm', 'lumen_pages_keys', 'lumen_pages_system', 'lumen_pages_screens', 'lumen_pages_gallery', 'lumen_gallery', 'lumen_pages_work', 'lumen_pages_kitty', 'lumen_previews', 'lumen_work', 'lumen_kitty']
  configure_file(input: 'src' / m + '.py.in', output: m + '.py',
                 configuration: conf, install_dir: pkgdatadir)
endforeach

foreach t : ['lumen-settings']
  configure_file(input: 'src' / t + '.py.in', output: t, configuration: conf,
                 install_dir: get_option('bindir'), install_mode: 'rwxr-xr-x')
endforeach

install_data('data/lumen-settings.desktop', install_dir: datadir / 'applications')

if get_option('nls')
  subdir('po')
endif
