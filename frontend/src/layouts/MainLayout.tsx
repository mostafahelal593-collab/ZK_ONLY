import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from '@/components/common/Sidebar';
import Header from '@/components/common/Header';

export default function MainLayout() {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen flex bg-brand-bg">
      <Sidebar open={open} onClose={() => setOpen(false)} />
      <div className="flex-1 min-w-0 flex flex-col">
        <Header onMenu={() => setOpen(true)} />
        <main className="p-4 md:p-6 flex-1"><Outlet /></main>
      </div>
    </div>
  );
}
