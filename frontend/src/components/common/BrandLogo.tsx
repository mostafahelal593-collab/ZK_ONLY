import clsx from 'clsx';

/** شعار TARABUT TECH (صورة). sm = الشريط الجانبي (h-10)، lg = صفحة الدخول (h-20). */
export default function BrandLogo({ size = 'sm', framed = false, className }: { size?: 'sm' | 'lg'; framed?: boolean; className?: string }) {
  const img = (
    <img
      src="/logo.jpeg"
      alt="TARABUT TECH"
      className={clsx('object-contain', size === 'lg' ? 'h-20 mx-auto' : 'h-10', className)}
    />
  );
  return framed ? <div className="inline-flex bg-white rounded-lg p-2">{img}</div> : img;
}
