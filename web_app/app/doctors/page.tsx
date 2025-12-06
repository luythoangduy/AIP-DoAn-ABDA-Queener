"use client";

import React, { useState, useEffect } from 'react';
import { Layout, Button, Dropdown, Card, Typography, Badge, Spin, Modal, List, Empty } from 'antd';
import {
  ArrowLeftOutlined,
  PlusOutlined,
  MessageOutlined,
  FileTextOutlined,
  SettingOutlined,
  LinkOutlined,
  DownOutlined,
  FolderOutlined,
  FolderOpenOutlined,
  MoreOutlined,
  EditOutlined,
  DeleteOutlined,
  BarChartOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  InfoCircleOutlined
} from '@ant-design/icons';
import { MenuProps } from 'antd';
import { formatDate } from '@/lib/date';
import FolderModal from '@/components/combination/folder-modal';
import ChatSessionModal from '@/components/combination/chat-session-modal';
import SettingsModal from '@/components/combination/setting';
import { useRouter } from 'next/navigation';
import useFolderManager from '@/hooks/useFolderManager';
import useFolderChatSessions from '@/hooks/useFolderChatSessions';
import useChatSessionManager from '@/hooks/useChatSessionManager';
import useChatbot from '@/hooks/useChatbot';
import TextChatbox from '@/components/combination/text-chatbox';
import RenameModal from '@/components/combination/rename-modal';
import DeleteConfirmModal from '@/components/combination/delete-confirm-modal';
import { Type } from '@/types/folder';
import { ChatSession, ChatItem } from '@/types/chatsession';
import { FaRegQuestionCircle } from "react-icons/fa";
import Footer from '@/components/single/footer';
import { PageUrl } from '@/configs/page.url';
import { toast } from 'sonner';
const { Sider, Content } = Layout;
const { Title, Text } = Typography;

const headerMenuItems: MenuProps['items'] = [
  {
    key: 'v1',
    label: 'Clini AI',
    icon: <DownOutlined />,
  },
];

export default function Page() {
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [chatInputValue, setChatInputValue] = useState('');
  const [expandedFolders, setExpandedFolders] = useState<Set<string>>(new Set());
  const [loadingFolders, setLoadingFolders] = useState<Set<string>>(new Set());
  const [selectedKey, setSelectedKey] = useState('new-chat');
  const [showAllDiseases, setShowAllDiseases] = useState(false);

  // Pipeline modal states
  const [folderModalVisible, setFolderModalVisible] = useState(false);
  const [chatSessionModalVisible, setChatSessionModalVisible] = useState(false);
  const [settingsVisible, setSettingsVisible] = useState(false);
  const [renameModalVisible, setRenameModalVisible] = useState(false);
  const [deleteConfirmVisible, setDeleteConfirmVisible] = useState(false);
  const [selectedFolderForEdit, setSelectedFolderForEdit] = useState<{ id: string; title: string; description?: string } | null>(null);
  const [editingType, setEditingType] = useState<'folder' | 'chatSession'>('folder');

  // Pipeline data
  const [folderData, setFolderData] = useState<{ id: string; title: string; description?: string; type?: Type } | null>(null);

  // Hooks for data management
  const {
    folders,
    getFoldersOfUser,
    isFetchingUserFolders,
    renameFolder,
    deleteFolder,
    isRenaming,
    isDeleting
  } = useFolderManager();

  const {
    folderChatSessions,
    addChatSessionToFolder,
    getChatSessionsForFolder,
    clearAllChatSessions,
    refreshFolderChatSessions
  } = useFolderChatSessions();

  const {
    currentChatSession,
    getChatSession,
    isFetching: isFetchingChatSession,
    renameChatSession,
    deleteChatSession,
    isRenaming: isRenamingChatSession,
    isDeleting: isDeletingChatSession,
    setCurrentChatSession
  } = useChatSessionManager();

  const {
    sendMessage: sendChatMessage,
    isSending: isSendingMessage,
    error: chatbotError,
    clearError: clearChatbotError
  } = useChatbot();
  
  // Fetch folders on component mount
  useEffect(() => {
    const fetchFolders = async () => {
      try {
        // Clear any existing chat sessions to avoid ID conflicts
        clearAllChatSessions();
        await getFoldersOfUser();
      } catch (error) {
        console.error('Error fetching folders:', error);
      }
    };

    fetchFolders();
  }, [getFoldersOfUser, clearAllChatSessions]);

  const toggleFolder = (folderId: string) => {
    const newExpanded = new Set(expandedFolders);
    if (newExpanded.has(folderId)) {
      newExpanded.delete(folderId);
    } else {
      newExpanded.add(folderId);
    }
    setExpandedFolders(newExpanded);
  };

  const handleMenuClick = async ({ key }: { key: string }) => {
    if (key === 'settings') {
      setSettingsVisible(true);
      return;
    }

    if (key === 'new-chat') {
      // Show the main content area for new chat
      setSelectedKey('new-chat');
      return;
    }

    const folder = folders.find(f => f.id === key);
    if (folder) {
      // Skip TEXT type folders - they are no longer supported
      if (folder.type === Type.TEXT) {
        return;
      }
      
      // Toggle folder expansion
      toggleFolder(key);
      setSelectedKey(key);
      
      // Fetch chat sessions for this folder if expanding
      if (!expandedFolders.has(key)) {
        // Folder is being expanded, fetch chat sessions
        setLoadingFolders(prev => new Set(prev).add(key));
        try {
          await getChatSessionsForFolder(key);
        } catch (error) {
          console.error('Error fetching chat sessions for folder:', error);
        } finally {
          setLoadingFolders(prev => {
            const newSet = new Set(prev);
            newSet.delete(key);
            return newSet;
          });
        }
      }
    } else {
      // Check if it's a chat session - look in all folders for the chat session
      let chatSession: ChatSession | null = null;

      // First check local state (from folderChatSessions)
      chatSession = Object.values(folderChatSessions)
        .flat()
        .find(session => session.id === key) || null;

      // If not found in local state, check backend data (from folder.chatSessionsInfo)
      // Note: ChatSessionInfo only has basic info, we'll fetch full ChatSession by ID
      let chatSessionId: string | null = null;
      if (!chatSession) {
        for (const folder of folders) {
          const backendChatSessions = folder.chatSessionsInfo || [];
          const foundSession = backendChatSessions.find(session => session.id === key);
          if (foundSession) {
            chatSessionId = foundSession.id;
            break;
          }
        }
      } else {
        chatSessionId = chatSession.id;
      }

      if (chatSessionId) {
        setSelectedKey(key);
        // Fetch the full chat session data with Result
        try {
          const fullChatSession = await getChatSession(chatSessionId);
          if (fullChatSession) {
            // The getChatSession hook already updates currentChatSession
            console.log('Chat session loaded:', fullChatSession);
            console.log('X-ray image URL:', fullChatSession.xrayImageUrl);
          }
        }
        catch (error) {
          console.error('Error fetching chat session:', error);
        }
      }
      else {
        console.warn('No chat session found with key:', key);
      }
    }

  };

  const handleSendChatMessage = async (message?: string) => {
    const messageToSend = message || chatInputValue;
    if (messageToSend.trim() && currentChatSession) {
      try {
        const response = await sendChatMessage(currentChatSession.id, {
          message: messageToSend,
          action: currentChatSession.chatItems && currentChatSession.chatItems.length > 0 ? 'continue_chat' : 'start_chat'
        });

        if (response) {
          setChatInputValue('');
          const updatedChatItems = [
            ...(currentChatSession.chatItems || []),
            response.userChatItem,
            response.botChatItem
          ];
          const updatedChatSession = {
            ...currentChatSession,
            chatItems: updatedChatItems,
            updatedDate: new Date().toISOString()
          };
          setCurrentChatSession(updatedChatSession);
        }
      } catch (error) {
        console.error('Error sending chat message:', error);
      }
    }
  };

  const handleFolderCreated = (data: { id: string; title: string; description?: string; type?: Type }) => {
    setFolderData(data);
    setFolderModalVisible(false);
    setChatSessionModalVisible(true);
    getFoldersOfUser();
  };

  const handleChatSessionCreated = async (data: { chatSession: { id: string; title: string; xrayImageUrl?: string; isDeleted?: boolean; createdDate?: string; updatedDate?: string; chatItems?: ChatItem[] }; title: string; files: File[] }) => {
    if (folderData && data.chatSession) {
      const chatSessionId = data.chatSession.id;
      
      const newChatSession = {
        id: data.chatSession.id,
        title: data.chatSession.title,
        xrayImageUrl: data.chatSession.xrayImageUrl,
        isDeleted: data.chatSession.isDeleted || false,
        createdDate: data.chatSession.createdDate,
        updatedDate: data.chatSession.updatedDate,
        chatItems: (data.chatSession.chatItems || []) as ChatItem[]
      };
      addChatSessionToFolder(folderData.id, newChatSession);
      
      // Expand the parent folder if not already expanded
      if (!expandedFolders.has(folderData.id)) {
        setExpandedFolders(prev => new Set(prev).add(folderData.id));
        // Fetch chat sessions for the folder
        await getChatSessionsForFolder(folderData.id);
      }
      
      // Automatically display the newly created analysis result
      setSelectedKey(chatSessionId);
      
      // Fetch the full chat session data with result to ensure we have all analysis data
      try {
        const fullChatSession = await getChatSession(chatSessionId);
        if (fullChatSession) {
          // The getChatSession hook already updates currentChatSession with the full result
          console.log('Analysis result displayed for new chat session:', fullChatSession);
          // Note: Success toast is already shown in the modal
        }
      } catch (error) {
        console.error('Error fetching chat session after creation:', error);
        // Even if fetching fails, the session was created and is in currentChatSession
      }
    }
    setChatSessionModalVisible(false);
    setFolderData(null);
  };

  const handlePipelineCancel = () => {
    setFolderModalVisible(false);
    setChatSessionModalVisible(false);
    setFolderData(null);
  };

  const handleFolderRename = (folder: { id: string; title: string; description?: string }) => {
    setSelectedFolderForEdit(folder);
    setEditingType('folder');
    setRenameModalVisible(true);
  };

  const handleFolderDelete = (folder: { id: string; title: string; description?: string }) => {
    setSelectedFolderForEdit(folder);
    setEditingType('folder');
    setDeleteConfirmVisible(true);
  };

  const handleRenameSubmit = async (newTitle: string, newDescription?: string) => {
    if (editingType === 'folder') {
      if (selectedFolderForEdit?.id) {
        await renameFolder(selectedFolderForEdit.id, {
          title: newTitle,
          description: newDescription
        });
      }
    } else {
      if (selectedFolderForEdit?.id) {
        await renameChatSession(selectedFolderForEdit.id, {
          title: newTitle
        });
        getFoldersOfUser();
      }
    }
    setRenameModalVisible(false);
    setSelectedFolderForEdit(null);
  };

  const handleDeleteConfirm = async () => {
    if (editingType === 'folder') {
      if (selectedFolderForEdit?.id) {
        await deleteFolder(selectedFolderForEdit.id);
      }
    } else {
      if (selectedFolderForEdit?.id) {
        const chatSessionId = selectedFolderForEdit.id;
        
        // Find the parent folder for this chat session
        let parentFolderId: string | null = null;
        for (const [folderId, sessions] of Object.entries(folderChatSessions)) {
          if (sessions.some(session => session.id === chatSessionId)) {
            parentFolderId = folderId;
            break;
          }
        }
        
        // If not found in folderChatSessions, check folders for chatSessionIds
        if (!parentFolderId) {
          for (const folder of folders) {
            if (folder.chatSessionIds?.includes(chatSessionId)) {
              parentFolderId = folder.id;
              break;
            }
          }
        }
        
        // Delete the chat session
        await deleteChatSession(chatSessionId);
        
        // Clear current chat session if it's the one being deleted
        if (currentChatSession?.id === chatSessionId) {
          setCurrentChatSession(null);
        }
        
        // Clear selected key if it's the deleted session
        if (selectedKey === chatSessionId) {
          setSelectedKey('new-chat');
        }
        
        // Refresh folders
        await getFoldersOfUser();
        
        // Refresh the folder's chat sessions if we found the parent folder
        if (parentFolderId) {
          await refreshFolderChatSessions(parentFolderId);
        }
        
        toast.success('Chat session deleted successfully');
      }
    }
    setDeleteConfirmVisible(false);
    setSelectedFolderForEdit(null);
  };

  const handleRenameCancel = () => {
    setRenameModalVisible(false);
    setSelectedFolderForEdit(null);
  };

  const handleDeleteCancel = () => {
    setDeleteConfirmVisible(false);
    setSelectedFolderForEdit(null);
  };

  const handleChatSessionRename = (session: { id: string; title: string }) => {
    setSelectedFolderForEdit(session);
    setEditingType('chatSession');
    setRenameModalVisible(true);
  };

  const handleChatSessionDelete = (session: { id: string; title: string }) => {
    setSelectedFolderForEdit(session);
    setEditingType('chatSession');
    setDeleteConfirmVisible(true);
  };



  const handleNewAnalysis = async (folder: { id: string; title: string; description?: string; type?: Type }) => {
    setChatSessionModalVisible(false);
    setFolderData({ id: folder.id, title: folder.title, description: folder.description, type: folder.type });
    setChatSessionModalVisible(true);
  };

  return (
    <div className="h-screen bg-white chat-interface">
      <Layout className="h-full">
        {/* Sidebar */}
        <Sider
          width={320}
          collapsed={collapsed}
          onCollapse={setCollapsed}
          className="bg-white border-r border-gray-200 shadow-sm"
          theme="light"
        >
          <div className="flex flex-col h-full">
            {/* Header */}
            <div className="p-4 border-b border-gray-100">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center space-x-2">
                  <div className="w-8 h-8 bg-gradient-to-br from-orange-400 to-orange-600 rounded-lg flex items-center justify-center">
                    <div className="w-4 h-4 bg-white rounded-sm"></div>
                  </div>
                  <span className="font-semibold text-lg text-gray-900">Clini AI Medical</span>
                </div>
                <Button
                  type="text"
                  icon={<ArrowLeftOutlined />}
                  className="text-gray-500 hover:text-gray-700"
                />
              </div>

              <Button
                type="primary"
                icon={<PlusOutlined />}
                className="w-full bg-orange-500 hover:bg-orange-600 border-orange-500 hover:border-orange-600 font-medium"
                size="large"
                onClick={() => setFolderModalVisible(true)}
              >
                New Analysis ⌘
              </Button>
            </div>

            {/* Navigation */}
            <div className="px-4 py-2">
              <div className="space-y-1">
                {/* <div
                  className={`flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-gray-50 cursor-pointer transition-colors ${selectedKey === 'new-chat'
                    ? 'bg-orange-50 border border-orange-200'
                    : ''
                    }`}
                  onClick={() => handleMenuClick({ key: 'new-chat' })}
                >
                  <MessageOutlined className="text-gray-500" />
                  <span className={`text-sm font-medium ${selectedKey === 'new-chat' ? 'text-orange-800' : 'text-gray-700'}`}>
                    New chat
                  </span>
                </div>

                <div className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-gray-50">
                  <FileTextOutlined className="text-gray-500" />
                  <span className="text-gray-700">
                    Report templates{' '}
                  </span>
                </div> */}
                
              </div>
            </div>

            {/* Folders List */}
            <div className="flex-1 overflow-y-auto px-4 py-2">
              {isFetchingUserFolders ? (
                <div className="flex justify-center items-center py-8">
                  <Spin size="large" />
                </div>
              ) : folders.length === 0 ? (
                <div className="text-center py-8 text-gray-500">
                  <FolderOutlined className="text-4xl mb-2" />
                  <div>No folders found</div>
                </div>
              ) : (
                folders.map((folder) => {
                  const backendChatSessions = folder.chatSessionsInfo || [];
                  const localChatSessions = folderChatSessions[folder.id] || [];
                  const allChatSessions = [...backendChatSessions, ...localChatSessions];
                  const uniqueChatSessions = allChatSessions.filter((session, index, self) =>
                    index === self.findIndex(s => s.id === session.id)
                  );

                  const totalChatSessions = uniqueChatSessions.length;

                  return (
                    <div key={folder.id} className="mb-4">
                      {/* Folder Header */}
                      <div
                        className={`group flex items-center space-x-2 px-3 py-2 rounded-lg cursor-pointer hover:bg-gray-50 transition-colors ${selectedKey === folder.id
                          ? 'bg-orange-50 border border-orange-200'
                          : ''
                          }`}
                        onClick={() => handleMenuClick({ key: folder.id })}
                      >
                        <div className={`transition-transform duration-200 ${expandedFolders.has(folder.id) ? 'rotate-90' : ''}`}>
                          <ArrowLeftOutlined className="text-xs text-gray-500" />
                        </div>
                        {loadingFolders.has(folder.id) ? (
                          <Spin size="small" />
                        ) : expandedFolders.has(folder.id) ? (
                          folder.type === Type.TEXT ? (
                            <MessageOutlined className="text-blue-500" />
                          ) : (
                            <FolderOpenOutlined className="text-orange-500" />
                          )
                        ) : (
                          folder.type === Type.TEXT ? (
                            <MessageOutlined className="text-gray-500" />
                          ) : (
                            <FolderOutlined className="text-gray-500" />
                          )
                        )}
                        <Text className={`text-sm font-medium flex-1 ${selectedKey === folder.id ? 'text-orange-800' : 'text-gray-700'
                          }`}>
                          {folder.title}
                        </Text>
                        <div className="flex items-center space-x-1">
                          {totalChatSessions > 0 && (
                            <Badge count={totalChatSessions} size="small" className="bg-gray-300 text-gray-700" />
                          )}
                          <Dropdown
                            menu={{
                              items: [
                                ...(folder.type === Type.ANALYZE ? [{
                                  key: 'new-analysis',
                                  label: 'New analysis',
                                  icon: <PlusOutlined />,
                                  onClick: () => {
                                    handleNewAnalysis(folder);
                                  }
                                }] : []),
                                {
                                  key: 'rename',
                                  label: 'Rename',
                                  icon: <EditOutlined />,
                                  onClick: (e) => {
                                    e.domEvent.stopPropagation();
                                    handleFolderRename(folder);
                                  }
                                },
                                {
                                  key: 'delete',
                                  label: 'Delete',
                                  icon: <DeleteOutlined />,
                                  danger: true,
                                  onClick: (e) => {
                                    e.domEvent.stopPropagation();
                                    handleFolderDelete(folder);
                                  }
                                }
                              ]
                            }}
                            trigger={['click']}
                            placement="bottomRight"
                          >
                            <Button
                              type="text"
                              size="small"
                              icon={<MoreOutlined />}
                              className="duration-200 hover:bg-gray-100"
                              onClick={(e) => e.stopPropagation()}
                            />
                          </Dropdown>
                        </div>
                      </div>

                      {/* Folder Description */}
                      {expandedFolders.has(folder.id) && folder.description && (
                        <div className="ml-6 mt-1 px-3 py-2 text-xs text-gray-500">
                          {folder.description}
                        </div>
                      )}

                      {/* Chat Sessions */}
                      {expandedFolders.has(folder.id) && uniqueChatSessions.length > 0 && (
                        <div className="ml-6 mt-1 space-y-1">
                          {uniqueChatSessions.map((session) => (
                            <div
                              key={session.id}
                              className={`group flex items-start space-x-2 px-3 py-2 rounded-lg cursor-pointer transition-colors ${selectedKey === session.id
                                ? 'bg-orange-50 border border-orange-200'
                                : 'hover:bg-gray-50'
                                }`}
                              onClick={() => handleMenuClick({ key: session.id })}
                            >
                              <MessageOutlined className="text-xs text-gray-400 mt-0.5 flex-shrink-0" />
                              <div className="flex-1 min-w-0">
                                <Text className={`text-sm line-clamp-2 ${selectedKey === session.id ? 'text-orange-800 font-medium' : 'text-gray-700'
                                  }`}>
                                  {session.title}
                                </Text>
                                <div className="text-xs text-gray-500 mt-1">
                                  {formatDate(
                                    session.updatedDate
                                      ? (typeof session.updatedDate === 'string' ? session.updatedDate : session.updatedDate.toISOString())
                                      : session.createdDate
                                        ? (typeof session.createdDate === 'string' ? session.createdDate : session.createdDate.toISOString())
                                        : ''
                                  )}
                                </div>
                              </div>
                              <div className="flex items-center mt-1">
                                <Dropdown
                                  menu={{
                                    items: [
                                      {
                                        key: 'rename',
                                        label: 'Rename',
                                        icon: <EditOutlined />,
                                        onClick: (e) => {
                                          e.domEvent.stopPropagation();
                                          handleChatSessionRename(session);
                                        }
                                      },
                                      {
                                        key: 'delete',
                                        label: 'Delete',
                                        icon: <DeleteOutlined />,
                                        danger: true,
                                        onClick: (e) => {
                                          e.domEvent.stopPropagation();
                                          handleChatSessionDelete(session);
                                        }
                                      }
                                    ]
                                  }}
                                  trigger={['click']}
                                  placement="bottomRight"
                                >
                                  <Button
                                    type="text"
                                    size="small"
                                    icon={<MoreOutlined />}
                                    className=""
                                    onClick={(e) => e.stopPropagation()}
                                  />
                                </Dropdown>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>

            {/* Settings */}
            <div className="px-4 py-2 border-t border-gray-100">
              <div
                className="flex items-center space-x-3 px-3 py-2 rounded-lg hover:bg-gray-50 cursor-pointer"
                onClick={() => handleMenuClick({ key: 'settings' })}
              >
                <SettingOutlined className="text-gray-500" />
                <Text className="text-gray-700">Settings</Text>
              </div>
            </div>
          </div>
        </Sider>

        {/* Main Content */}
        <Layout>
          <Content className="bg-white">
            <div className="h-full flex flex-col">
              {/* Header */}
              <div className="flex items-center justify-between p-4 border-b border-gray-100">
                <div className="flex items-center space-x-2">
                  <Dropdown menu={{ items: headerMenuItems }} trigger={['click']}>
                    <Button type="text" className="text-lg font-medium text-gray-900">
                      Medical Clini AI <DownOutlined />
                    </Button>
                  </Dropdown>
                </div>

                <div className="flex items-center space-x-3">
                  <Button type="text" icon={<FaRegQuestionCircle />} className="text-gray-500" />
                  <Button type="text" icon={<LinkOutlined />} className="text-gray-500" />
                </div>
              </div>

              {/* Main Content Area - Scrollable */}
              <div className="flex-1 overflow-y-auto">
                {selectedKey ? (
                  selectedKey === 'new-chat' ? (
                    <div className="flex-1 flex flex-col items-center justify-center p-8">
                      <div className="text-center">
                        <MessageOutlined className="text-6xl text-gray-400 mb-4" />
                        <Title level={3} className="text-gray-500 mb-2">
                          Welcome to Medical Clini AI
                        </Title>
                        <Text className="text-gray-400">
                          Create a new analysis to get started with X-ray analysis
                        </Text>
                      </div>
                    </div>
                  ) : folders.find(f => f.id === selectedKey) ? (
                    <div className="flex flex-col items-center justify-center p-8 h-full">
                      <div className="text-center"></div>
                    </div>
                  ) : (
                    <div className="p-6">
                      {isFetchingChatSession ? (
                        <div className="flex justify-center items-center h-full">
                          <Spin size="large" />
                        </div>
                      ) : currentChatSession ? (
                        <div className="mx-auto">

                          {(() => {
                            return (
                              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                                <div className="space-y-6">
                                  <div className="sticky top-6">
                                    {/* X-ray Image Section */}
                                    {currentChatSession.xrayImageUrl && (
                                      <div className="mb-6">
                                        <div className="flex items-center justify-between mb-4">
                                          <Title level={4} className="text-gray-900 mb-0 flex items-center">
                                            <FileTextOutlined className="mr-2 text-orange-500" />
                                            X-ray Image
                                          </Title>
                                        </div>
                                        <div className="bg-white p-4 rounded-lg shadow-sm border border-gray-200">
                                          <img
                                            src={currentChatSession.xrayImageUrl}
                                            alt="X-ray Image"
                                            className="w-full h-auto rounded-lg shadow-sm"
                                            style={{ maxHeight: '500px', objectFit: 'contain' }}
                                            onError={(e) => {
                                              console.error('Failed to load X-ray image:', currentChatSession.xrayImageUrl);
                                              (e.target as HTMLImageElement).style.display = 'none';
                                            }}
                                          />
                                        </div>
                                        
                                      </div>
                                    )}

                                    {/* Analysis Results Section */}
                                    <Title level={4} className="text-gray-900 mb-4 flex items-center">
                                      <FileTextOutlined className="mr-2 text-orange-500" />
                                      Analysis Results
                                    </Title>

                                    {currentChatSession.result && (
                                      <div className="space-y-4">
                                        {currentChatSession.result.gradcamAnalyses && Object.keys(currentChatSession.result.gradcamAnalyses).length > 0 && (
                                          <>
                                            {currentChatSession.result.modelUsed?.toLowerCase() === 'ensemble' ? (
                                              // Split into 3 blocks for ensemble
                                              <>
                                                {/* DANN Model Block */}
                                                {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                  .filter(([key]) => key.endsWith('_dann'))
                                                  .length > 0 && (
                                                  <Card 
                                                    title={
                                                      <span className="flex items-center">
                                                        <ExperimentOutlined className="mr-2" />
                                                        DANN Model GradCAM
                                                      </span>
                                                    } 
                                                    size="small"
                                                  >
                                                    <div className="grid grid-cols-2 gap-2">
                                                      {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                        .filter(([key]) => key.endsWith('_dann'))
                                                        .map(([key, url]) => {
                                                          const displayKey = key.replace('_dann', '').replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                                                          return (
                                                            <div key={key} className="text-center">
                                                              <img
                                                                src={url}
                                                                alt={displayKey}
                                                                className="w-full h-24 object-cover rounded shadow-sm"
                                                              />
                                                              <Text className="text-xs text-gray-600 mt-1 block">
                                                                {displayKey}
                                                              </Text>
                                                            </div>
                                                          );
                                                        })}
                                                    </div>
                                                  </Card>
                                                )}

                                                {/* VGG_CBAM Model Block */}
                                                {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                  .filter(([key]) => key.endsWith('_vgg_cbam'))
                                                  .length > 0 && (
                                                  <Card 
                                                    title={
                                                      <span className="flex items-center">
                                                        <ExperimentOutlined className="mr-2" />
                                                        VGG CBAM Model GradCAM
                                                      </span>
                                                    } 
                                                    size="small"
                                                  >
                                                    <div className="grid grid-cols-2 gap-2">
                                                      {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                        .filter(([key]) => key.endsWith('_vgg_cbam'))
                                                        .map(([key, url]) => {
                                                          const displayKey = key.replace('_vgg_cbam', '').replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                                                          return (
                                                            <div key={key} className="text-center">
                                                              <img
                                                                src={url}
                                                                alt={displayKey}
                                                                className="w-full h-24 object-cover rounded shadow-sm"
                                                              />
                                                              <Text className="text-xs text-gray-600 mt-1 block">
                                                                {displayKey}
                                                              </Text>
                                                            </div>
                                                          );
                                                        })}
                                                    </div>
                                                  </Card>
                                                )}

                                                {/* Memory Model Block */}
                                                {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                  .filter(([key]) => key.endsWith('_memory'))
                                                  .length > 0 && (
                                                  <Card 
                                                    title={
                                                      <span className="flex items-center">
                                                        <ExperimentOutlined className="mr-2" />
                                                        Memory Model GradCAM
                                                      </span>
                                                    } 
                                                    size="small"
                                                  >
                                                    <div className="grid grid-cols-2 gap-2">
                                                      {Object.entries(currentChatSession.result.gradcamAnalyses)
                                                        .filter(([key]) => key.endsWith('_memory'))
                                                        .map(([key, url]) => {
                                                          const displayKey = key.replace('_memory', '').replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                                                          return (
                                                            <div key={key} className="text-center">
                                                              <img
                                                                src={url}
                                                                alt={displayKey}
                                                                className="w-full h-24 object-cover rounded shadow-sm"
                                                              />
                                                              <Text className="text-xs text-gray-600 mt-1 block">
                                                                {displayKey}
                                                              </Text>
                                                            </div>
                                                          );
                                                        })}
                                                    </div>
                                                  </Card>
                                                )}
                                              </>
                                            ) : (
                                              // Single model - display as before
                                              <Card title="GradCAM Analysis" size="small">
                                                <div className="grid grid-cols-2 gap-2">
                                                  {Object.entries(currentChatSession.result.gradcamAnalyses).map(([key, url]) => (
                                                    <div key={key} className="text-center">
                                                      <img
                                                        src={url}
                                                        alt={key}
                                                        className="w-full h-24 object-cover rounded shadow-sm"
                                                      />
                                                      <Text className="text-xs text-gray-600 mt-1 block">
                                                        {key.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase())}
                                                      </Text>
                                                    </div>
                                                  ))}
                                                </div>
                                              </Card>
                                            )}
                                          </>
                                        )}

                                        {currentChatSession.result.predictedDiseases && (
                                          <Card title="Disease Predictions" size="small">
                                            <div className="space-y-2">
                                              {(showAllDiseases
                                                ? currentChatSession.result.predictedDiseases
                                                : currentChatSession.result.predictedDiseases.slice(0, 5)
                                              ).map((disease, index) => (
                                                <div key={index} className="flex justify-between items-center p-2 bg-gray-50 rounded text-sm">
                                                  <span className="font-medium">{disease.disease}</span>
                                                  <span className="text-orange-600 font-bold">
                                                    {(disease.confidence * 100).toFixed(1)}%
                                                  </span>
                                                </div>
                                              ))}
                                              {currentChatSession.result.predictedDiseases.length > 5 && (
                                                <div className="flex justify-center mt-2">
                                                  <Button
                                                    type="link"
                                                    size="small"
                                                    onClick={() => setShowAllDiseases(!showAllDiseases)}
                                                    className="text-blue-600 hover:text-blue-800 p-0 h-auto"
                                                  >
                                                    {showAllDiseases ? 'Show Less' : `Show More (${currentChatSession.result.predictedDiseases.length - 5} more)`}
                                                  </Button>
                                                </div>
                                              )}
                                            </div>
                                          </Card>
                                        )}

                                        {currentChatSession.result.conciseConclusion && (
                                          <Card title="Concise Conclusion" size="small">
                                            <Text className="text-gray-700 text-sm">
                                              {currentChatSession.result.conciseConclusion}
                                            </Text>
                                          </Card>
                                        )}

                                        {currentChatSession.result.comprehensiveAnalysis && (
                                          <Card title="Comprehensive Analysis" size="small">
                                            <Text className="text-gray-700 whitespace-pre-wrap text-sm">
                                              {currentChatSession.result.comprehensiveAnalysis}
                                            </Text>
                                          </Card>
                                        )}
                                      </div>
                                    )}
                                  </div>
                                </div>

                                <div className="space-y-6">
                                  <Title level={4} className="text-gray-900 mb-4 flex items-center">
                                    <InfoCircleOutlined className="mr-2 text-orange-500" />
                                    Analysis Metadata
                                  </Title>

                                  {currentChatSession.result && (
                                    <div className="space-y-4">
                                      {/* Top K Diseases */}
                                      {currentChatSession.result.topKDiseases && currentChatSession.result.topKDiseases.length > 0 && (
                                        <Card title={
                                          <span className="flex items-center">
                                            <BarChartOutlined className="mr-2" />
                                            Top K Diseases
                                          </span>
                                        } size="small">
                                          <List
                                            dataSource={currentChatSession.result.topKDiseases}
                                            renderItem={(disease, index) => (
                                              <List.Item>
                                                <div className="flex justify-between items-center w-full">
                                                  <span className="font-medium">{index + 1}. {disease.disease}</span>
                                                  <Badge count={(disease.confidence * 100).toFixed(2) + '%'} showZero color="orange" />
                                                </div>
                                              </List.Item>
                                            )}
                                          />
                                        </Card>
                                      )}

                                      {/* All Probabilities */}
                                      {currentChatSession.result.allProbabilities && Object.keys(currentChatSession.result.allProbabilities).length > 0 && (
                                        <Card title={
                                          <span className="flex items-center">
                                            <DatabaseOutlined className="mr-2" />
                                            All Probabilities
                                          </span>
                                        } size="small">
                                          <div className="max-h-64 overflow-y-auto">
                                            <List
                                              dataSource={Object.entries(currentChatSession.result.allProbabilities).sort((a, b) => b[1] - a[1])}
                                              renderItem={([disease, probability]) => (
                                                <List.Item>
                                                  <div className="flex justify-between items-center w-full">
                                                    <span>{disease}</span>
                                                    <span className="font-semibold text-orange-600">
                                                      {(probability * 100).toFixed(4)}%
                                                    </span>
                                                  </div>
                                                </List.Item>
                                              )}
                                            />
                                          </div>
                                        </Card>
                                      )}

                                      {/* Model Confidence */}
                                      {currentChatSession.result.modelConfidence && (
                                        <Card title={
                                          <span className="flex items-center">
                                            <ExperimentOutlined className="mr-2" />
                                            Model Confidence
                                          </span>
                                        } size="small">
                                          <div className="space-y-2">
                                            <div className="flex justify-between">
                                              <span>Max Confidence:</span>
                                              <span className="font-semibold">{(currentChatSession.result.modelConfidence.maxConfidence * 100).toFixed(2)}%</span>
                                            </div>
                                            <div className="flex justify-between">
                                              <span>Average Confidence:</span>
                                              <span className="font-semibold">{(currentChatSession.result.modelConfidence.averageConfidence * 100).toFixed(2)}%</span>
                                            </div>
                                            <div className="flex justify-between">
                                              <span>Diseases Detected:</span>
                                              <Badge count={currentChatSession.result.modelConfidence.numDiseasesDetected} showZero />
                                            </div>
                                            <div className="flex justify-between">
                                              <span>Threshold Used:</span>
                                              <span className="font-semibold">{currentChatSession.result.modelConfidence.thresholdUsed.toFixed(4)}</span>
                                            </div>
                                          </div>
                                        </Card>
                                      )}

                                      {/* Model Used */}
                                      {currentChatSession.result.modelUsed && (
                                        <Card title={
                                          <span className="flex items-center">
                                            <ExperimentOutlined className="mr-2" />
                                            Model Information
                                          </span>
                                        } size="small">
                                          <div className="flex justify-between items-center">
                                            <span>Model Used:</span>
                                            <Badge 
                                              count={currentChatSession.result.modelUsed.toUpperCase()} 
                                              color={currentChatSession.result.modelUsed.toLowerCase() === 'ensemble' ? 'blue' : 'green'} 
                                            />
                                          </div>
                                        </Card>
                                      )}
                                    </div>
                                  )}

                                  {!currentChatSession.result && (
                                    <Empty 
                                      description="No analysis metadata available" 
                                      image={Empty.PRESENTED_IMAGE_SIMPLE}
                                    />
                                  )}
                                </div>
                              </div>
                            );
                          })()}
                        </div>
                      ) : (
                        <div className="flex flex-col items-center justify-center h-full">
                          <MessageOutlined className="text-6xl text-gray-400 mb-4" />
                          <Title level={3} className="text-gray-500 mb-2">
                            Chat Session Not Found
                          </Title>
                          <Text className="text-gray-400">
                            The selected chat session could not be loaded.
                          </Text>
                        </div>
                      )}
                    </div>
                  )
                ) : (
                  <div className="flex-1 flex flex-col items-center justify-center p-8">
                    <div className="text-center">
                      <MessageOutlined className="text-6xl text-gray-400 mb-4" />
                      <Title level={3} className="text-gray-500 mb-2">
                        Welcome to Clini AI
                      </Title>
                      <Text className="text-gray-400">
                        Select &quot;New chat&quot; from the sidebar to get started
                      </Text>
                    </div>
                  </div>
                )}
              </div>

              {/* Footer */}
              <Footer />


            </div>
          </Content>
        </Layout>
      </Layout>

      {/* Pipeline Modals */}
      <FolderModal
        visible={folderModalVisible}
        onClose={handlePipelineCancel}
        onFolderCreated={handleFolderCreated}
      />

      {folderData && chatSessionModalVisible && (
        <ChatSessionModal
          visible={chatSessionModalVisible}
          onClose={handlePipelineCancel}
          onComplete={handleChatSessionCreated}
          folderData={folderData}
          patientData={null}
          onRefreshFolders={getFoldersOfUser}
        />
      )}

      <SettingsModal
        visible={settingsVisible}
        onClose={() => setSettingsVisible(false)}
      />

      {/* Rename Modal */}
      <RenameModal
        visible={renameModalVisible}
        editingType={editingType}
        selectedItem={selectedFolderForEdit}
        isRenaming={isRenaming}
        isRenamingChatSession={isRenamingChatSession}
        onCancel={handleRenameCancel}
        onSubmit={handleRenameSubmit}
      />

      {/* Delete Confirmation Modal */}
      <DeleteConfirmModal
        visible={deleteConfirmVisible}
        editingType={editingType}
        selectedItem={selectedFolderForEdit}
        isDeleting={isDeleting}
        isDeletingChatSession={isDeletingChatSession}
        onCancel={handleDeleteCancel}
        onConfirm={handleDeleteConfirm}
      />

    </div>
  );
}

