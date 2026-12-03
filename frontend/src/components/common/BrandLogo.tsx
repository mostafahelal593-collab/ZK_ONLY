import clsx from 'clsx';

/** TARABUT TECH text logo. `light` = for dark backgrounds. */
export default function BrandLogo({ light = false, size = 'md' }: { light?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const big = size === 'lg';
  return (
    <div className="flex items-center gap-3" dir="ltr">
      <div className={clsx('relative shrink-0', big ? 'w-14 h-14' : 'w-10 h-10')}>
        <span className="absolute top-0 end-0 rounded-full bg-accent" style={{ width: '62%', height: '62%' }} />
        <span className="absolute top-[18%] start-0 rounded-full bg-primary-light" style={{ width: '38%', height: '38%' }} />
        <span className="absolute bottom-0 start-[22%] rounded-md bg-primary-light" style={{ width: '22%', height: '62%' }} />
      </div>
      <div className="leading-none">
        <div className={clsx('font-black tracking-[0.18em]', big ? 'text-2xl' : 'text-base', light ? 'text-white' : 'text-primary')}>TARABUT</div>
        <div className={clsx('font-bold tracking-[0.3em]', big ? 'text-xl' : 'text-sm', 'text-accent')}>TECH</div>
      </div>
    </div>
  );
}
