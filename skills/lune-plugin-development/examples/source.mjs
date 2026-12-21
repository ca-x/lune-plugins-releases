export const meta = {
  id: 'org.example.shorts', version: '1.0.0', name: '演示短片',
  kind: 'source', protocol: 1, mature: false,
};
const film = { id: 'bunny', title: 'Big Buck Bunny', year: 2008, type: 'movie' };
const page = (match, cursor) => ({ items: match && !cursor ? [film] : [], next: null });
export default function createSource() {
  return {
    catalog: {
      getCategories: () => [{ id: 'short', label: '短片' }],
      list: ({ categoryId, cursor }) => page(!categoryId || categoryId === 'short', cursor),
    },
    search: {
      search: ({ query, cursor }) => page(film.title.toLowerCase().includes(query.toLowerCase()), cursor),
    },
    media: {
      getDetail({ id }) {
        if (id !== film.id) throw new Error('Unknown title');
        return { ...film, playlists: [{ id: 'main', episodes: [{ id: '1', label: '正片' }] }] };
      },
      resolvePlayback({ mediaId, playlistId, episodeId }) {
        if (mediaId !== film.id || playlistId !== 'main' || episodeId !== '1') throw new Error('Unknown episode');
        // Mux test stream for integration checks only. Replace it before deployment.
        return { streams: [{ url: 'https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8', format: 'hls' }] };
      },
    },
  };
}
