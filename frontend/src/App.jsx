import { useState } from 'react';
import Chat from './components/Chat';
import './App.css';
import Header from './components/Header';

function App() {
  return (
    <div className="app">
      <Header />
      <Chat />
    </div>
  );
}

export default App;