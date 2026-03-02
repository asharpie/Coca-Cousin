import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Analytics } from '@vercel/analytics/react';
import Layout from './components/Layout';
import Dashboard from './pages/Dashboard';
import CounterfeitDetection from './pages/CounterfeitDetection';
import DomainMonitoring from './pages/DomainMonitoring';
import AmbushMarketing from './pages/AmbushMarketing';
import SentimentMonitoring from './pages/SentimentMonitoring';

export default function App() {
  return (
    <BrowserRouter>
      <Analytics />
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Dashboard />} />
          <Route path="/counterfeit" element={<CounterfeitDetection />} />
          <Route path="/domains" element={<DomainMonitoring />} />
          <Route path="/ambush" element={<AmbushMarketing />} />
          <Route path="/sentiment" element={<SentimentMonitoring />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
